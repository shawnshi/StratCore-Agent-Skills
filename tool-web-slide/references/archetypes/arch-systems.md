# 工业级系统架构与跨角色协同拓扑蓝图库 (Architecture & Agentic System Archetypes v2.6)

本文件提供架构工程类原型（`architecture-d1`、`architecture-d2`、`bimodal-swimlane`、`agent-swarm`、`lego-composable`、`hardware-teardown`）的 v2.6 标准骨架。**v2.6 严禁在 SVG 内使用字符 `➔` 冒充工程箭头，且单页 `.svg-flow-line` 流光动画严格 `<= 4` 条。**

## 1. 原型 D-1：企业级多层双翼参考架构 (`architecture-d1` + `.stage-open`)

直接调用 `"type": "architecture_d1"`：左右治理支柱采用**沉稳实线铆钉横栓 + `<defs><marker>` 矢量箭头**锁死各层（杜绝 12 根虚线同时蠕动），仅核心语义耦合舱保留低频呼吸流光：

```html
<div class="canvas-card layout-architecture-d1 flex-1 min-h-0">
  <div class="stage-open flex-1">
    <div class="svg-stage">
      <script type="application/json" data-svg-chart>
      {
        "type": "architecture_d1",
        "coupling_banner": "⚡ 语义本体校验 × 智能体规划双向耦合舱",
        "coupling_indices": [1, 2],
        "left_pillar": "左翼 · 运行时安全治理",
        "right_pillar": "右翼 · 医疗工程驾驭",
        "layers": [
          {"code": "L4", "title": "多端角色协同层", "blocks": ["专业桌面工作台", "移动伴随终端", "按需意图卡片", "生态开放门户"]},
          {"code": "L3", "title": "智能体编排运行时", "blocks": ["多模态意图路由", "任务分解状态机", "工具沙盒执行器", "人工终审签章流"]},
          {"code": "L2", "title": "领域知识与规则中枢", "blocks": ["行业本体知识图谱", "确定性风控规则库", "高可信循证证据池", "时序上下文记忆"]},
          {"code": "L1", "title": "可组装微服务与算力底座", "blocks": ["核心主数据索引", "高吞吐事件总线", "标准化协议网关", "院内异构算力池"]}
        ]
      }
      </script>
    </div>
  </div>
</div>
```

## 2. 原型 R：跨角色正交泳道与 BPMN 网关图 (`swimlane_dag`)

`swimlane_dag` 原生绘制多角色横向泳道、正交圆角折线路由（`H → Q → V`）、`<marker>` 矢量箭头、边标签胶囊 (`edge.label`) 及回流绕行（`col` 逆向不穿模）。节点 `kind` 支持：`step`（默认）、`start`、`end`、`subprocess`、`event`/`timer`、`hitl`（人工审批菱形）、`xor`/`and`/`or`（BPMN 排他/并行/包容网关）：

```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "swimlane_dag",
      "lanes": ["临床医护专家", "智能体协同中枢", "核心记录底座"],
      "nodes": [
        {"id": "n0", "lane": 0, "col": 0, "label": "床旁语音查房", "kind": "start"},
        {"id": "n1", "lane": 1, "col": 1, "label": "要素提取与结构化", "kind": "subprocess"},
        {"id": "n2", "lane": 0, "col": 2, "label": "医生核对分流", "kind": "xor"},
        {"id": "n3", "lane": 2, "col": 3, "label": "法定留痕归档落库", "kind": "end"}
      ],
      "edges": [
        {"from": "n0", "to": "n1"},
        {"from": "n1", "to": "n2"},
        {"from": "n2", "to": "n1", "label": "驳回补全"},
        {"from": "n2", "to": "n3", "label": "签章通过", "hero": true}
      ]
    }
    </script>
  </div>
</div>
```

## 3. 原型 D-2 / Q：三阶乐高可组装拓扑与蜂群极坐标网 (`lego-composable` / `agent_swarm_polar`)

- **HTML 状态机连接件**：使用 `<span class="c-step-arrow"></span>`（空标签自动渲染 CSS 几何矢量箭头杆，替代字符 `➔`）串联 `.c-flow-step`，下方配 `.c-gateway-chip` 与自带双凸起卡榫的 `.c-lego-block`。
- **极坐标蜂群拓扑**：调用 `"type": "agent_swarm_polar"` 自动渲染双向 `<marker>` 实线辐射矢量与中心轨道环（支持长名双行折行与中心半径防碰撞）；三栏副驾界面调用 `"type": "workstation_copilot_ui"`（支持长句双行智能折行，零截断）。

## 4. 原型 X / AA / AB（v3.6 新增）：集成部署拓扑 (`deployment_topology`)、数据模型 ER 图 (`er_schema`) 与交互时序图 (`sequence_diagram`)

- **系统集成与部署拓扑（`deployment_topology`）**：支持网络分区容器（`DMZ` / `VPC` / `院内核心网`）、节点类型（`gateway` / `service` / `db` / `cluster`）、`ha` 主备标签与双向加密链路：
```json
{
  "type": "deployment_topology",
  "zones": [
    {"id": "dmz", "title": "DMZ 接入边界区", "badge": "HTTPS / TLS 1.3", "role": "secondary", "nodes": [
      {"id": "gw", "label": "API 安全网关", "sub": "零信任鉴权", "kind": "gateway", "ha": "主备 HA"}
    ]},
    {"id": "core", "title": "院内私有云核心域", "badge": "K8s 集群", "role": "accent", "nodes": [
      {"id": "orch", "label": "智能体编排引擎", "sub": "状态机调度", "kind": "cluster"},
      {"id": "msl", "label": "医疗语义服务层", "sub": "术语实时映射", "kind": "service"}
    ]},
    {"id": "data", "title": "核心数据持久化域", "badge": "国密加密", "role": "indigo", "nodes": [
      {"id": "db", "label": "临床主数据仓库", "sub": "读写分离", "kind": "db", "ha": "双活"}
    ]}
  ],
  "links": [
    {"from": "gw", "to": "orch", "label": "mTLS 路由", "bidirectional": true},
    {"from": "orch", "to": "msl", "label": "语义校验"},
    {"from": "msl", "to": "db", "label": "受控读写", "hero": true}
  ]
}
```

- **数据模型与 ER 图（`er_schema`）**：支持 `PK`/`FK` 字段徽章、字段类型及标准 Crow's Foot 基数（`1:1` / `1:N` / `N:M` / `0:N`）：
```json
{
  "type": "er_schema",
  "entities": [
    {"id": "pat", "name": "PATIENT_MPI", "role": "secondary", "fields": [
      {"name": "mpi_id", "type": "UUID", "key": "PK"},
      {"name": "id_card_hash", "type": "CHAR(64)"},
      {"name": "updated_at", "type": "TIMESTAMP"}
    ]},
    {"id": "enc", "name": "ENCOUNTER_VISIT", "role": "accent", "fields": [
      {"name": "visit_id", "type": "UUID", "key": "PK"},
      {"name": "mpi_id", "type": "UUID", "key": "FK"},
      {"name": "dept_code", "type": "VARCHAR"}
    ]},
    {"id": "ord", "name": "CLINICAL_ORDER", "role": "indigo", "fields": [
      {"name": "order_id", "type": "UUID", "key": "PK"},
      {"name": "visit_id", "type": "UUID", "key": "FK"},
      {"name": "sign_status", "type": "ENUM"}
    ]}
  ],
  "relations": [
    {"from": "pat", "to": "enc", "cardinality": "1:N", "label": "1:N 就诊归档"},
    {"from": "enc", "to": "ord", "cardinality": "1:N", "label": "1:N 医嘱闭环"}
  ]
}
```

- **系统交互时序图（`sequence_diagram`）**：支持生命线、激活条（`activate`）、同步/异步/返回/自调用消息及 `alt`/`loop`/`opt` 组合片段：
```json
{
  "type": "sequence_diagram",
  "participants": [
    {"id": "doc", "label": "医生工作站", "role": "secondary"},
    {"id": "agent", "label": "临床智能体", "role": "accent"},
    {"id": "rule", "label": "本体规则库", "role": "indigo"},
    {"id": "emr", "label": "EMR 核心库", "role": "muted"}
  ],
  "messages": [
    {"from": "doc", "to": "agent", "label": "提交查房语义指令", "kind": "sync", "activate": true},
    {"from": "agent", "to": "rule", "label": "禁忌症与医保规则核验", "kind": "sync"},
    {"from": "rule", "to": "agent", "label": "返回循证依据与拦截标", "kind": "return"},
    {"from": "agent", "to": "agent", "label": "结构化字段自检", "kind": "self"},
    {"from": "agent", "to": "emr", "label": "异步写入草稿待签章", "kind": "async"}
  ],
  "fragments": [
    {"kind": "loop", "label": "规则校验直至零冲突", "start_step": 1, "end_step": 2}
  ]
}
```
