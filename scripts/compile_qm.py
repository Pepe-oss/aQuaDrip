#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Qt Linguist 的 .ts 编译成 .qm(纯标准库,不需要 Qt 工具链)。

与 Qt lrelease 的输出格式一致(Qt 5/6 的 Releaser):大端字节序,依次是
语言 / 哈希表 / 消息 / 上下文哈希表几个块,没有 obsolete 与空译文的消息。
本机没有 lrelease 时用它代替;有 lrelease 时二者任选。

用法:
    python scripts/compile_qm.py <输入.ts> [输出.qm] [--check]
    --check  逐条回读编译结果,确认每条译文都能按 (上下文, 源文本) 取到
"""
import struct
import sys
import xml.etree.ElementTree as ET

MAGIC = bytes([0x3c, 0xb8, 0x64, 0x18, 0xca, 0xef, 0x9c, 0x95,
               0xcd, 0x21, 0x1c, 0xbf, 0x60, 0xa1, 0xbd, 0xdd])
TAG_END, TAG_TRANSLATION, TAG_SOURCE, TAG_CONTEXT, TAG_COMMENT = 1, 3, 6, 7, 8
BLOCK_LANG, BLOCK_DEPS, BLOCK_HASHES, BLOCK_MESSAGES, BLOCK_CONTEXTS = 0xa7, 0x96, 0x42, 0x69, 0x2f


def elf_hash(data: bytes) -> int:
    """Qt 的 ELF 哈希(32 位);结果为 0 时取 1"""
    h = 0
    for k in data:
        h = ((h << 4) + k) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h or 1


def qstring(text: str) -> bytes:
    """QDataStream 的 QString:uint32 字节长度 + UTF-16 大端"""
    data = text.encode("utf-16-be")
    return struct.pack(">I", len(data)) + data


def qbytes(data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + data


def block(tag: int, data: bytes) -> bytes:
    return struct.pack(">BI", tag, len(data)) + data


def read_ts(path: str):
    """→ (language, [(context, source, comment, [translation, …]), …])"""
    root = ET.parse(path).getroot()
    messages = []
    for ctx in root.findall("context"):
        name = ctx.findtext("name") or ""
        for m in ctx.findall("message"):
            tr = m.find("translation")
            kind = (tr.get("type") or "") if tr is not None else ""
            if tr is None or kind in ("obsolete", "vanished"):
                continue
            forms = ["".join(n.itertext()) for n in tr.findall("numerusform")]
            text = "".join(tr.itertext()) if tr.text is not None else ""
            if not forms:
                forms = [text]
            if not any(f.strip() for f in forms):
                continue                        # 空译文 = 未译,不写入
            messages.append((name, m.findtext("source") or "",
                             m.findtext("comment") or "", forms))
    return root.get("language") or "", messages


def compile_qm(language: str, messages) -> bytes:
    messages = sorted(messages, key=lambda t: (t[0].encode("utf-8"), t[1].encode("utf-8"),
                                               t[2].encode("utf-8")))
    msg_buf = bytearray()
    offsets = []
    for ctx, src, comment, forms in messages:
        h = elf_hash(src.encode("utf-8") + comment.encode("utf-8"))
        offsets.append((h, len(msg_buf)))
        for form in forms:
            msg_buf += struct.pack(">B", TAG_TRANSLATION) + qstring(form)
        msg_buf += struct.pack(">B", TAG_COMMENT) + qbytes(comment.encode("utf-8"))
        msg_buf += struct.pack(">B", TAG_SOURCE) + qbytes(src.encode("utf-8"))
        msg_buf += struct.pack(">B", TAG_CONTEXT) + qbytes(ctx.encode("utf-8"))
        msg_buf += struct.pack(">B", TAG_END)

    out = bytearray(MAGIC)
    if language:
        out += block(BLOCK_LANG, language.encode("utf-8"))
    hash_buf = bytearray()
    for h, off in sorted(offsets):
        hash_buf += struct.pack(">II", h, off)
    if hash_buf:
        out += block(BLOCK_HASHES, bytes(hash_buf))
    if msg_buf:
        out += block(BLOCK_MESSAGES, bytes(msg_buf))

    # 上下文哈希表:uint16 表长;uint16 表[表长];Pascal 字符串池(偏移须为偶数)
    contexts = sorted({m[0].encode("utf-8") for m in messages})
    if contexts:
        n = len(contexts)
        if n < 200:
            size = 151 if n < 60 else 503
        elif n < 2500:
            size = 1511 if n < 750 else 5003
        else:
            size = 15013 if n < 10000 else 3 * n // 2
        table = [0] * size
        buckets = {}
        for c in contexts:
            buckets.setdefault(elf_hash(c) % size, []).append(c)
        pool = bytearray(b"\x00\x00")           # 偏移 0 的条目不可用
        upto = 2
        for i in sorted(buckets):
            table[i] = upto >> 1
            for c in buckets[i]:
                c = c[:255]
                pool += struct.pack(">B", len(c)) + c
                upto += 1 + len(c)
            if upto & 1:
                pool += b"\x00"
                upto += 1
        ctx_buf = struct.pack(">H", size) + struct.pack(f">{size}H", *table) + pool
        out += block(BLOCK_CONTEXTS, bytes(ctx_buf))
    return bytes(out)


def read_qm(data: bytes):
    """回读 .qm → {(context, source): [translation, …]}(用于自检)"""
    assert data[:16] == MAGIC, "QM 魔数不对"
    blocks = {}
    pos = 16
    while pos < len(data) - 4:
        tag, length = struct.unpack_from(">BI", data, pos)
        pos += 5
        if not tag or not length:
            break
        blocks[tag] = data[pos:pos + length]
        pos += length
    msgs = blocks[BLOCK_MESSAGES]
    out = {}
    for p in range(0, len(blocks[BLOCK_HASHES]), 8):
        _h, off = struct.unpack_from(">II", blocks[BLOCK_HASHES], p)
        q = off
        forms, ctx, src = [], "", ""
        while True:
            tag = msgs[q]
            q += 1
            if tag == TAG_END:
                break
            (n,) = struct.unpack_from(">I", msgs, q)
            q += 4
            raw = msgs[q:q + n]
            q += n
            if tag == TAG_TRANSLATION:
                forms.append(raw.decode("utf-16-be"))
            elif tag == TAG_SOURCE:
                src = raw.decode("utf-8")
            elif tag == TAG_CONTEXT:
                ctx = raw.decode("utf-8")
        out[(ctx, src)] = forms
    # 上下文哈希表(可能缺失:旧工具链不写)里的每个上下文都应能在池里按桶找到
    if BLOCK_CONTEXTS in blocks:
        ctxs = blocks[BLOCK_CONTEXTS]
        known = {c for c, _ in out}
        size = struct.unpack_from(">H", ctxs, 0)[0]
        table = struct.unpack_from(f">{size}H", ctxs, 2)
        pool = ctxs[2 + 2 * size:]
        for off in table:
            if off:
                n = pool[2 * off]
                assert bytes(pool[2 * off + 1:2 * off + 1 + n]).decode("utf-8") in known, \
                    "上下文哈希表损坏"
    return out


def main(argv) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    check = "--check" in argv
    if not args:
        print(__doc__)
        return 2
    src = args[0]
    dst = args[1] if len(args) > 1 else src[:-3] + ".qm" if src.endswith(".ts") else src + ".qm"
    language, messages = read_ts(src)
    data = compile_qm(language, messages)
    if check:
        back = read_qm(data)
        for ctx, text, _comment, forms in messages:
            got = back.get((ctx, text))
            if got != forms:
                print(f"回读不一致: {ctx!r} / {text!r}: {got!r} != {forms!r}")
                return 1
    with open(dst, "wb") as fh:
        fh.write(data)
    print(f"{src} -> {dst}: {len(messages)} 条消息, {len({m[0] for m in messages})} 个上下文, {len(data)} 字节")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
