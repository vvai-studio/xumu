// 示例录屏脚本：打开同目录的 demo_page.html，点输入框、打字、点保存。
//   node rec/record.mjs rec/example_take.mjs --out example/media/rec_demo
// 换成真实产品时：url 写产品页面地址（自己的产品或官方公开演示），run() 里按口播顺序写操作，
// 每个要在成片里对上的动作前 mark()，箭头和推近要指的元素用 probe() 记下矩形。
export const url = "demo_page.html";
export const viewport = [1280, 720];
export const scale = 3;

export async function run(r) {
  await r.probe("card", "form");
  await r.probe("input", "#name");
  await r.probe("button", "#go");
  r.mark("start"); await r.hold(0.8);
  r.mark("toInput"); await r.moveTo("#name", 0.6, { fx: 0.4 });
  await r.click();
  r.mark("type"); await r.type("小林", 4);
  await r.hold(0.4);
  r.mark("toSave"); await r.moveTo("#go", 0.5);
  await r.hold(0.15);
  r.mark("save"); await r.click();
  await r.hold(0.3); await r.probe("msg", "#msg", "已保存");
  await r.hold(1.2);
  r.mark("end");
}
