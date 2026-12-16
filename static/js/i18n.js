// Text-only bindings. Keep user input, PDF blobs and the current print route in place.
const I18n = (() => {
  const picker = document.getElementById("language");
  const translations = new WeakMap();
  let english = false;
  try { english = localStorage.getItem("inkyard_language") === "en"; } catch {}

  function render(node) {
    for (const [property, pair] of translations.get(node)) {
      node[property] = english ? pair.en : pair.zh;
    }
  }

  function bind(node, en, zh, property = "textContent") {
    if (!translations.has(node)) {
      translations.set(node, new Map());
      node.setAttribute("data-localized", "");
    }
    translations.get(node).set(property, {en, zh});
    node[property] = english ? en : zh;
  }

  for (const [attr, prop] of [["data-en", "textContent"], ["data-en-placeholder", "placeholder"],
                              ["data-en-title", "title"], ["data-en-alt", "alt"]]) {
    document.querySelectorAll("[" + attr + "]").forEach(node => {
      bind(node, node.getAttribute(attr), node[prop].trim(), prop);
    });
  }

  // Capture both variants before a progress or error message replaces the hint.
  function resetText(node) {
    const {en, zh} = translations.get(node).get("textContent");
    return () => bind(node, en, zh);
  }

  function apply() {
    document.documentElement.lang = picker.value = english ? "en" : "zh-CN";
    const range = document.getElementById("pageRange");
    if (/^(all|全部)$/i.test(range.value.trim())) range.value = english ? "all" : "全部";
    document.querySelectorAll("[data-localized]").forEach(render);
  }
  apply();
  picker.addEventListener("change", () => {
    english = picker.value === "en";
    apply();
    try { localStorage.setItem("inkyard_language", picker.value); } catch {}
  });

  const messages = new Map([
    ["Checking server…", "正在检查服务器…"],
    ["Server ready", "服务器已就绪"],
    ["Server not configured", "服务器尚未配置"],
    ["Server unavailable", "服务器不可用"],
    ["Printer unreachable", "无法连接打印机"],
    ["Direct IPP", "IPP 直连"],
    ["Checking IPP…", "正在检查 IPP…"],
    ["IPP ready", "IPP 已就绪"],
    ["IPP unavailable", "IPP 不可用"],
    ["Document removed from queue", "已从队列移除文件"],
    ["Enter a name or alias.", "请填写姓名或昵称。"],
    ["Portal link copied to clipboard!", "已复制打印网址。"],
    ["Failed to load statistics", "无法加载打印统计。"],
    ["Only PDF files are supported.", "仅支持 PDF 文件。"],
    ["Choose up to 20 nonempty files, 100 MiB combined.", "请选择非空 PDF，最多 20 个文件，合计不超过 100 MiB。"],
    ["Document engine unavailable", "无法加载本地 PDF 处理组件。"],
    ["Local engine unavailable. Reload and reopen your documents.", "本地处理组件不可用，请刷新后重新打开文件。"],
    ["Unable to open this PDF.", "无法打开此 PDF，请重新导出后再试。"],
    ["Unable to render this page.", "无法预览此页。"],
    ["Unable to export this PDF.", "无法导出此 PDF，请检查文件或尝试原样打印。"],
    ["Document closed", "文件已关闭。"],
    ["Choose a PDF up to 100 MiB.", "请选择不超过 100 MiB 的 PDF。"],
    ["This file is not a PDF.", "文件内容不是 PDF。"],
    ["Incomplete PDF. Export it again.", "PDF 文件不完整，请重新导出。"],
    ["Choose an unlocked PDF.", "请选择未加密的 PDF。"],
    ["Use a PDF with 1 to 500 pages.", "PDF 页数必须在 1 至 500 页之间。"],
    ["Page dimensions too large. Resize pages before printing.", "页面尺寸过大，请缩小页面后再打印。"],
    ["Output too large. Select fewer pages.", "导出文件过大，请减少所选页数。"],
    ["PDF too large. Select fewer pages.", "PDF 过大，请减少所选页数。"],
    ["Delivery uncertain. Check the printer before retrying.", "无法确认投递结果，重试前请先检查打印机。"],
    ["Submission not confirmed.", "未能确认提交结果，请检查打印队列。"],
    ["Printing is not configured.", "服务器尚未配置打印功能。"],
    ["Printer busy. Try again later.", "打印机忙，请稍后重试。"],
    ["Check the PDF, title, name and print settings.", "请检查 PDF、任务名称、姓名和打印设置。"],
    ["No printer port is available.", "没有可用的打印端口。"],
    ["Already submitted. Check the printer queue before retrying.", "任务已提交，重试前请先检查打印队列。"],
    ["Delivery uncertain. Check the printer queue before retrying.", "无法确认投递结果，重试前请先检查打印队列。"],
    ["Printer rejected the job.", "打印机拒绝了该任务。"],
    ["Enter the full printer URI, e.g. ipp://printer.local:631/ipp/print", "请输入完整的打印机地址，例如 ipp://printer.local:631/ipp/print"],
    ["Invalid printer hostname.", "打印机主机名无效。"],
    ["Shorten the document title, printer URI or name.", "请缩短任务名称、打印机地址或姓名。"],
    ["Delivery uncertain. Check the printer queue before retrying or switching.", "无法确认投递结果，重试或切换方式前请先检查打印队列。"],
    ["Cannot verify IPP. Check the URI, network access and browser permissions (CORS / HTTPS), or select Server. No PDF sent.",
      "无法验证 IPP。请检查地址、网络和浏览器权限（CORS / HTTPS），或改用服务器打印。未发送 PDF。"],
    ["Printer is not accepting jobs.", "打印机暂不接收任务。"],
    ["This device does not advertise IPP Print-Job. Select Server.", "设备未声明支持 IPP Print-Job，请使用服务器打印。"],
    ["The printer did not confirm PDF support over IPP. Select Server.", "打印机未确认支持通过 IPP 接收 PDF，请使用服务器打印。"]
  ]);

  function zh(message) {
    const key = message.replace(/^\w*Error: /, "");
    if (messages.has(key)) return messages.get(key);
    const sent = key.match(/^Sent via ([A-Z0-9-]+)$/);
    if (sent) return "已通过 " + sent[1] + " 发送";
    const rejected = key.match(/^Printer rejected the (job|check) \(IPP (0x[0-9a-f]+)\)\.$/);
    if (rejected) return "打印机拒绝了" + (rejected[1] === "job" ? "打印任务" : "连接检查") + "（IPP " + rejected[2] + "）。";
    const accepted = key.match(/^Accepted via IPP(?: · Job (\d+))?( · Some options may have changed)?$/);
    if (accepted) return "IPP 已接收" + (accepted[1] ? " · 任务 " + accepted[1] : "") +
      (accepted[2] ? " · 部分选项可能已调整" : "");
    return "操作未完成，请检查文件或打印设置。";
  }

  return {bind, zh, resetText, all: () => english ? "all" : "全部"};
})();
