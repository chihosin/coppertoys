export const repository = "https://github.com/chihosin/coppertoys";

export const workflowStages = {
  schematics: ["guides/schematics.md", "/docs/schematics/", "Schematics", "原理图"],
  design: ["guides/design.md", "/docs/design/", "Layout, routing & pours", "布局、布线与铺铜"],
  inspection: ["guides/inspection.md", "/docs/inspection/", "Checks & simulation", "设计检查与仿真"],
  fabrication: ["guides/fabrication.md", "/docs/fabrication/", "Fabrication & 3D assembly", "制造与装配建模"],
};

export const groups = [
  {
    label: "Getting started", zh: "快速入门",
    pages: [
      ["guides/index.md", "/docs/", "Overview", "概览"],
      ["guides/start.md", "/docs/start/", "Installation and Orbit", "安装与运行 Orbit"],
      ["guides/project.md", "/docs/project/", "Open a saved project", "读取已有工程"],
      ["guides/agent.md", "/docs/agent/", "Review with an agent", "用 AI 助手评审设计"],
    ],
  },
  {
    label: "PCB workflows", zh: "PCB 工作流",
    pages: [
      workflowStages.schematics,
      workflowStages.design,
      workflowStages.inspection,
      ["guides/simulation.md", "/docs/simulation/", "RF and thermal analysis", "射频与热仿真"],
      workflowStages.fabrication,
    ],
  },
  {
    label: "Examples", zh: "项目案例",
    pages: [
      ["Orbit.md", "/examples/orbit/", "Orbit", "Orbit 双层板"],
      ["Simcom-A7680C-Shield.md", "/examples/a7680c/", "A7680C Shield", "A7680C 扩展板"],
    ],
  },
  {
    label: "Concepts", zh: "基本概念",
    pages: [
      ["guides/projects.md", "/docs/project-structure/", "Projects, boards and copies", "工程、板与副本"],
      ["guides/verification.md", "/docs/verification/", "What each check proves", "各项检查能验证什么"],
    ],
  },
  {
    label: "Reference", zh: "参考",
    pages: [["guides/reference.md", "/docs/reference/", "SDK and CLI", "SDK 与命令行"]],
  },
];

export const pages = new Map(groups.flatMap(group => group.pages.map(([file, route]) => [file, route])));
export const assets = [
  "a7680c-shield-drawing.svg", "orbit-layers.svg", "microstrip.svg",
  "logo.svg", "logo-horizontal.svg", "logo-compact.svg",
  "orbit.png", "viewer.png", "compare.png", "thermal.png",
  ...["hero", "assembly", "field", "junction", "routing", "thermal"].map(view => "a7680c-shield-" + view + ".png"),
];
