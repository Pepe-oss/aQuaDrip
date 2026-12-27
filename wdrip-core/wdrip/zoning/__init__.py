# -*- coding: utf-8 -*-
"""分区（轮灌小区）水力与规划模块。

由 LateralML（论文《分区代理计划》配套代码）移植：

  geometry   平面几何工具
  solver     分区解析求解器（Newton 链解）、进口候选、单区精确评估
  surrogate  分区水力代理（numpy 推理）与适用域判定
  planner    优先度分区规划器（分域 → 切带 → 切段 → 逐区查询 → 评分）
  mainline   树状主管（MST）设计
  routing    树状主管的避让布线（绕开分区支管 / 引水管 / 阀门，纯 numpy）

典型用法::

    from wdrip.zoning import PriorityGrid, PlannerConfig, ZoneSpec, plan, verify

    grid = PriorityGrid(mask, priority, cell_m=2.0)
    cfg = PlannerConfig(spec=ZoneSpec(submain_d_mm=110.0), source_head_m=15.0)
    result = plan(grid, cfg, source_xy=(x, y))
    report = verify(result)

平地、Hazen-Williams；规格与坐标单位均为米制。
"""

from .geometry import MU, col_span, col_spans, convex_hull, is_convex, poly_area, \
    random_convex, row_span
from .mainline import (DEFAULT_DIAMETERS, DEFAULT_HF_CAP, DEFAULT_PRICE,
                       DEFAULT_ROUTE, MainlineDesign, MainlineEdge,
                       design_tree, design_tree_optimal, mst_parents,
                       route_order, star_design)
from .planner import (ENGINES, VALVE_STUB_M, DomainSummary, PlannedZone, PlanResult,
                      PlannerConfig, PriorityGrid, VerifyResult,
                      design_mainline, plan, query_zone, required_head,
                      segment_domains, trust_surrogate, verify, zone_costs,
                      zone_head_demand)
from .routing import (DEFAULT_CLEARANCE_M, NODE_APPROACH_M, NODE_CLEARANCE_FACTOR,
                      NODE_POINT_CLEARANCE_M, path_length, route_edge, route_tree,
                      seg_seg_distance, trimmed_obstacles)
from .solver import (INLET_MODES, P_GRID_WIDE, InletResult, LateralResponse,
                     ZoneEvaluation, ZoneGeom, ZoneSolution, ZoneSolver,
                     ZoneSpec, ZoningCancelled, build_zone,
                     christiansen_cu, coverage_ratio, evaluate_zone,
                     hw_loss, inlet_candidates, inlet_xfrac, solve_chain_batch,
                     solve_chain_robust, y_wide_of)
from .surrogate import (MODEL_PATH, NumpySurrogate, correct_roughness,
                        feature_rows, in_domain, load_surrogate, shape_features,
                        spec_features)

__all__ = [
    "MU", "col_span", "col_spans", "convex_hull", "is_convex", "poly_area",
    "random_convex", "row_span",
    "DEFAULT_DIAMETERS", "DEFAULT_HF_CAP", "DEFAULT_PRICE", "DEFAULT_ROUTE",
    "MainlineDesign", "MainlineEdge", "design_tree", "design_tree_optimal",
    "mst_parents", "route_order", "star_design",
    "ENGINES", "VALVE_STUB_M", "DomainSummary", "PlannedZone", "PlanResult",
    "PlannerConfig", "PriorityGrid", "VerifyResult", "design_mainline", "plan",
    "query_zone", "required_head", "segment_domains", "trust_surrogate", "verify",
    "zone_costs", "zone_head_demand",
    "DEFAULT_CLEARANCE_M", "NODE_APPROACH_M", "NODE_CLEARANCE_FACTOR",
    "NODE_POINT_CLEARANCE_M", "path_length", "route_edge", "route_tree",
    "seg_seg_distance", "trimmed_obstacles",
    "INLET_MODES", "P_GRID_WIDE", "InletResult", "LateralResponse",
    "ZoneEvaluation", "ZoneGeom", "ZoneSolution", "ZoneSolver", "ZoneSpec",
    "ZoningCancelled", "build_zone", "christiansen_cu", "coverage_ratio",
    "evaluate_zone", "hw_loss", "inlet_candidates", "inlet_xfrac",
    "solve_chain_batch", "solve_chain_robust", "y_wide_of",
    "MODEL_PATH", "NumpySurrogate", "correct_roughness", "feature_rows",
    "in_domain", "load_surrogate", "shape_features", "spec_features",
]
