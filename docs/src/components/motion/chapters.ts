// Embedded cuts follow the camera clock of the full study and end on a labelled shot.
export const chapterSeconds = 12;
export const chapters = [
  {
    id: "placement", en: "Layout", cn: "摆放", start: 0, end: 8.85, still: 1.55, beats: 4,
    anchor: "from-schematic-to-placement",
    text: "Watch the fitted parts separate into groups. The headers and antenna stay fixed while the airwires show which groups connect.",
    zh: "固定排针和天线，拆开各组器件。看飞线怎样连接 SIM 卡座、USB-C 接口和 LTE 模组。",
  },
  {
    id: "routing", en: "Routing", cn: "布线", start: 12.82, end: 23.6, still: 15.5, beats: 3,
    anchor: "routing-around-the-antenna",
    text: "Follow the RF feed from U2.32 to the antenna. Then look through the board at the 0.22 mm gap between the USB traces.",
    zh: "沿 U2 第 32 脚追到天线焊盘，再透视底层，查看 USB 差分对的 0.22 mm 线间距。",
  },
  {
    id: "pours", en: "Fill", cn: "铺铜", start: 25.35, end: 35.5, still: 31, beats: 3,
    anchor: "routing-around-the-antenna",
    text: "The orange VBAT island links U1 and C4 to the modem. The ground copper stops before it reaches the antenna.",
    zh: "橙色 VBAT 铜岛把稳压器 U1 和电容 C4 接到模组。四层地铜都为天线留出净空。",
  },
  {
    id: "checks", en: "Checks", cn: "检查", start: 36.8, end: 46.6, still: 45.5, beats: 3,
    anchor: "a-junction-that-passed-drc",
    text: "Both revisions passed DRC. A separate check found the acute STATUS junction. A vertical exit of 0.88 mm opened it to 90°.",
    zh: "两版都通过了 DRC。中心线检查发现 STATUS 分支有一处锐角，垂直引出 0.88 mm 后夹角变为 90°。",
  },
  {
    id: "rf", en: "RF", cn: "射频", start: 48.4, end: 58.9, still: 54, beats: 3,
    anchor: "where-does-the-field-concentrate",
    text: "Compare three openEMS field maps on the same scale. At 1.8 GHz the field concentrates near the open antenna pads.",
    zh: "用同一色标对比三个频点的 openEMS 仿真结果。1.8 GHz 时，强电场集中在开路的天线焊盘附近。",
  },
  {
    id: "thermal", en: "Thermal", cn: "热仿真", start: 60, end: 71.9, still: 64.5, beats: 2,
    anchor: "where-does-the-heat-go",
    text: "Change the input from the 5 V header to USB-C. The steady-state model shifts the hottest package from U1 to D10.",
    zh: "从 5 V 排针切换到 USB-C 供电。在两次稳态热仿真中，预测的最高封装温度从稳压器 U1 转到二极管 D10。",
  },
] as const;

export const sequenceRate = 1.5;
export function sequencePosition(seconds: number) {
  const time = seconds % (chapters.length * chapterSeconds);
  return { time, index: Math.floor(time / chapterSeconds) };
}
