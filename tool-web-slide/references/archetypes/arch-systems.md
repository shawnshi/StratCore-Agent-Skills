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

## 2. 原型 R：跨角色正交泳道与菱形 HITL 审批网关 (`swimlane_dag`)

v2.6 新增 `"type": "swimlane_dag"`，原生绘制多角色横向泳道、正交圆角折线路由（`H → Q → V`）、`<marker>` 矢量箭头与 `kind: "hitl"` 靛蓝菱形人工授权网关：

```html
<div class="stage-open flex-1">
  <div class="svg-stage">
    <script type="application/json" data-svg-chart>
    {
      "type": "swimlane_dag",
      "lanes": ["临床医护专家", "智能体协同中枢", "核心记录底座"],
      "nodes": [
        {"id": "n1", "lane": 0, "col": 0, "label": "床旁自然语音查房"},
        {"id": "n2", "lane": 1, "col": 1, "label": "实时要素提取与病历预填"},
        {"id": "n3", "lane": 0, "col": 2, "label": "医生核对签章", "kind": "hitl"},
        {"id": "n4", "lane": 2, "col": 3, "label": "法定留痕归档落库", "kind": "end"}
      ],
      "edges": [
        {"from": "n1", "to": "n2"},
        {"from": "n2", "to": "n3"},
        {"from": "n3", "to": "n4", "hero": true}
      ]
    }
    </script>
  </div>
</div>
```

## 3. 原型 D-2 / Q：三阶乐高可组装拓扑与蜂群极坐标网 (`lego-composable` / `agent_swarm_polar`)

- **HTML 状态机连接件**：使用 `<span class="c-step-arrow"></span>`（空标签自动渲染 CSS 几何矢量箭头杆，替代字符 `➔`）串联 `.c-flow-step`，下方配 `.c-gateway-chip` 与自带双凸起卡榫的 `.c-lego-block`。
- **极坐标蜂群拓扑**：调用 `"type": "agent_swarm_polar"` 自动渲染双向 `<marker>` 实线辐射矢量与中心轨道环；三栏副驾界面调用 `"type": "workstation_copilot_ui"`（支持长句双行智能折行，零截断）。
