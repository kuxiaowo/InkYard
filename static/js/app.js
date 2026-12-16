/**
 * Printer InkSaver - Frontend Application Logic
 * Apple-style minimalist UI, visual page selection sidebar, multi-file queue,
 * collapsible advanced settings, dark mode manual toggle, and Canon printer dispatch.
 */

document.addEventListener("DOMContentLoaded", () => {
  const {bind, zh} = I18n;
  // State
  let uploadedDocs = [];
  let currentDoc = null;
  let currentPage = 1;
  let selectedPages = new Set(); // 1-indexed page numbers
  
  // Advanced Settings State
  let currentBinding = "long"; // "long" | "short"
  let currentCollate = true;
  let currentNup = 1; // 1 | 2 | 4

  const engine = new DocumentQueue();
  const localStatus = document.getElementById("localStatus");
  let busy = false;
  let canPrint = false;

  // Elements - Header & Theme
  const themeLightBtn = document.getElementById("themeLightBtn");
  const themeDarkBtn = document.getElementById("themeDarkBtn");
  const themeAutoBtn = document.getElementById("themeAutoBtn");
  const printerStatusDot = document.getElementById("printerStatusDot");
  const printerStatusText = document.getElementById("printerStatusText");
  const openConnectBtn = document.getElementById("openConnectBtn");
  const openStatsBtn = document.getElementById("openStatsBtn");
  const heroPortalUrl = document.getElementById("heroPortalUrl");
  const networkBadge = document.getElementById("networkBadge");

  // Elements - Upload & Queue
  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("fileInput");
  const docQueueSection = document.getElementById("docQueueSection");
  const docQueueList = document.getElementById("docQueueList");
  const addMoreFilesBtn = document.getElementById("addMoreFilesBtn");
  const queueBadge = document.getElementById("queueBadge");
  const docPill = document.getElementById("docPill");
  const docName = document.getElementById("docName");
  const docDetails = document.getElementById("docDetails");
  const removeDocBtn = document.getElementById("removeDocBtn");

  // Elements - Sidebar Page Gallery
  const pageSidebar = document.getElementById("pageSidebar");
  const sidebarPageCount = document.getElementById("sidebarPageCount");
  const selectAllPagesBtn = document.getElementById("selectAllPagesBtn");
  const deselectAllPagesBtn = document.getElementById("deselectAllPagesBtn");
  const sidebarEmptyState = document.getElementById("sidebarEmptyState");
  const pageThumbnailGallery = document.getElementById("pageThumbnailGallery");

  // Elements - Live Preview
  const previewContainer = document.getElementById("previewContainer");
  const previewBox = document.getElementById("previewBox");
  const previewImg = document.getElementById("previewImg");
  const pageStepperLabel = document.getElementById("pageStepperLabel");
  const prevPageBtn = document.getElementById("prevPageBtn");
  const nextPageBtn = document.getElementById("nextPageBtn");

  // Elements - Print Details
  const studentNameInput = document.getElementById("studentName");
  const jobNameInput = document.getElementById("jobName");
  const duplexToggle = document.getElementById("duplexToggle");
  const pageRangeInput = document.getElementById("pageRange");
  const copiesInput = document.getElementById("copiesInput");
  const printerIpInput = document.getElementById("printerIp");

  // Elements - Advanced Settings Accordion
  const advancedSettingsCard = document.getElementById("advancedSettingsCard");
  const advancedSettingsToggle = document.getElementById("advancedSettingsToggle");
  const advancedSummary = document.getElementById("advancedSummary");
  const bindingEdgeControl = document.getElementById("bindingEdgeControl");
  const collateControl = document.getElementById("collateControl");
  const nupControl = document.getElementById("nupControl");

  // Elements - Eco Ticker
  const metricSheets = document.getElementById("metricSheets");
  const metricTrees = document.getElementById("metricTrees");
  const propagandaQuote = document.getElementById("propagandaQuote");

  // Elements - Actions
  const printBtn = document.getElementById("printBtn");
  const batchPrintBtn = document.getElementById("batchPrintBtn");
  const batchCountBadge = document.getElementById("batchCountBadge");
  const downloadBtn = document.getElementById("downloadBtn");
  const toast = document.getElementById("toast");

  // Modals
  const successModal = document.getElementById("successModal");
  const closeModalBtn = document.getElementById("closeModalBtn");

  const statsModal = document.getElementById("statsModal");
  const closeStatsBtn = document.getElementById("closeStatsBtn");

  const connectModal = document.getElementById("connectModal");
  const closeConnectModalBtn = document.getElementById("closeConnectModalBtn");
  const copyUrlBtn = document.getElementById("copyUrlBtn");
  const printPosterBtn = document.getElementById("printPosterBtn");
  const connectModalUrl = document.getElementById("connectModalUrl");
  const qrCanvasContainer = document.getElementById("qrCanvasContainer");

  // =========================================================================
  // 1. Theme Management (Light / Dark / Auto Manual Switcher)
  // =========================================================================
  function applyTheme(theme) {
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.setAttribute("data-theme", "auto");
    }
    try { localStorage.setItem("inkyard_theme", theme); } catch {}
    
    // Update theme switcher buttons
    [themeLightBtn, themeDarkBtn, themeAutoBtn].forEach(btn => {
      if (btn) btn.classList.remove("active");
    });
    if (theme === "light" && themeLightBtn) themeLightBtn.classList.add("active");
    else if (theme === "dark" && themeDarkBtn) themeDarkBtn.classList.add("active");
    else if (themeAutoBtn) themeAutoBtn.classList.add("active");
  }

  applyTheme(document.documentElement.dataset.theme || "auto");

  if (themeLightBtn) themeLightBtn.addEventListener("click", () => applyTheme("light"));
  if (themeDarkBtn) themeDarkBtn.addEventListener("click", () => applyTheme("dark"));
  if (themeAutoBtn) themeAutoBtn.addEventListener("click", () => applyTheme("auto"));

  // =========================================================================
  // 2. Student Name & Network Portal Info
  // =========================================================================
  // Direct printing is independent of gateway availability and credentials.
  const directRoute = document.getElementById("directRoute");
  const serverRoute = document.getElementById("serverRoute");
  const directPanel = document.getElementById("directPanel");
  const gatewayPanel = document.getElementById("gatewayPanel");
  const gateway = gatewayPanel.dataset.origin;
  const ippUri = document.getElementById("ippUri");
  const checkIpp = document.getElementById("checkIpp");
  const ippResult = document.getElementById("ippResult");
  const resetHint = I18n.resetText(ippResult);
  let direct = false, checking = false, routeVersion = 0;

  function connection(label, state = "pending") {
    bind(printerStatusText, label, zh(label));
    printerStatusDot.className = "status-dot " + state;
  }

  async function selectRoute(useDirect) {
    const version = ++routeVersion;
    direct = useDirect;
    for (const [button, active] of [[directRoute, direct], [serverRoute, !direct]]) {
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    document.getElementById("serverSubtitle").hidden = direct;
    document.getElementById("directSubtitle").hidden = !direct;
    directPanel.hidden = !direct;
    gatewayPanel.hidden = direct;
    openStatsBtn.hidden = direct || !!gateway;
    studentNameInput.required = !direct;
    ippUri.required = direct;
    canPrint = direct;
    checking = false;
    checkIpp.disabled = !direct;
    ippUri.disabled = !direct;
    refreshActions();
    if (direct) {
      resetHint();
      connection("Direct IPP");
      return;
    }
    connection("Checking server…");
    bind(printerIpInput, "Checking…", "正在检查…", "value");
    const info = document.getElementById("gatewayInfo");
    const origin = gateway || location.origin;
    function gatewayInfo(en = "", cn = "") {
      bind(info, "Gateway · " + origin + en, "打印服务器 · " + origin + cn);
    }
    gatewayInfo();
    try {
      const res = await fetch(gateway + "/api/printer_status", {redirect: "error", signal: AbortSignal.timeout(10000)});
      if (!res.ok) throw Error();
      const data = await res.json();
      if (version !== routeVersion) return;
      canPrint = Boolean(data.enabled);
      bind(printerIpInput, data.ip || "Not configured", data.ip || "未配置", "value");
      connection(!canPrint ? "Server not configured" : data.online ? "Server ready" : "Printer unreachable",
        canPrint && data.online ? "" : "offline");
      if (!canPrint) gatewayInfo(" · Configure the printer on the server.", " · 请在服务器上配置打印机。");
    } catch {
      if (version !== routeVersion) return;
      bind(printerIpInput, "Unavailable", "不可用", "value");
      connection("Server unavailable", "offline");
      gatewayInfo(" · Check the gateway address and try Server again.", " · 请检查服务器地址，然后重新选择服务器打印。");
    }
    refreshActions();
  }

  async function verifyDirect(showFailure = false) {
    const version = ++routeVersion;
    checking = true;
    checkIpp.disabled = true;
    refreshActions();
    connection("Checking IPP…");
    bind(ippResult, "Checking the printer without sending a file…", "正在检查打印机，不会发送文件…");
    try {
      const target = await DirectIPP.check(ippUri.value);
      if (version !== routeVersion) return;
      connection("IPP ready", "");
      bind(ippResult, "Printer accepts PDF over IPP.", "打印机支持通过 IPP 接收 PDF。");
      return target;
    } catch (error) {
      if (version === routeVersion) {
        connection("IPP unavailable", "offline");
        bind(ippResult, error.message, zh(error.message));
        if (showFailure) showToast(error.message, true);
      }
    } finally {
      if (version === routeVersion) {
        checking = false;
        checkIpp.disabled = false;
        refreshActions();
      }
    }
  }

  if (!directRoute.disabled) {
    checkIpp.addEventListener("click", () => verifyDirect());
    ippUri.addEventListener("input", () => selectRoute(true));
    directRoute.addEventListener("click", () => selectRoute(true));
  }
  serverRoute.addEventListener("click", () => selectRoute(false));
  selectRoute(false);

  // 3. Batch File Upload & Document Queue Management
  // =========================================================================
  if (dropZone) {
    ["dragenter", "dragover"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropZone.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropZone.classList.remove("dragover");
      });
    });

    dropZone.addEventListener("drop", (e) => {
      const files = e.dataTransfer.files;
      if (files.length > 0) {
        handleBatchUpload(files);
      }
    });

    dropZone.addEventListener("click", () => fileInput.click());
  }

  if (fileInput) {
    fileInput.addEventListener("change", (e) => {
      if (e.target.files.length > 0) {
        handleBatchUpload(e.target.files);
      }
    });
  }

  if (addMoreFilesBtn) {
    addMoreFilesBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      fileInput.click();
    });
  }

  async function handleBatchUpload(fileList) {
    const files = Array.from(fileList);
    fileInput.value = "";
    if (busy || !files.length) return;
    busy = true;
    refreshActions();
    let notice;
    function fileError(file, message) {
      const prefix = file.name + " · ";
      notice = [prefix + message, prefix + zh(message)];
      showToast(notice[0], true, notice[1]);
    }
    try {
      for (const file of files) {
        if (!/\.pdf$/i.test(file.name)) {
          fileError(file, "Only PDF files are supported.");
          continue;
        }
        if (engine.worker) bind(localStatus, "Opening " + file.name + " locally…", "正在本机打开 " + file.name + "…");
        else bind(localStatus, "Loading the local document engine (about 31 MB on first use)…",
          "正在加载本地 PDF 处理组件（首次使用需下载约 31 MB）…");
        try {
          const doc = await engine.submit({op: "open", file});
          doc.filename = file.name;
          doc.clean_title = file.name.replace(/\.[^.]+$/, "");
          doc.file_size = (doc.size / 1024).toFixed(0) + " KB";
          doc.selectedPages = selectedRange("all", doc.total_pages);
          doc.pageRange = "all";
          uploadedDocs.push(doc);
          if (!currentDoc) setActiveDocument(doc);
          else renderDocQueue();
        } catch (err) {
          fileError(file, err.message);
        }
      }
    } finally {
      busy = false;
      if (notice) bind(localStatus, ...notice);
      else localHint();
      refreshActions();
    }
  }

  const localHint = I18n.resetText(localStatus);

  function normalizedRange() {
    const value = pageRangeInput.value.trim().replaceAll("，", ",");
    return value === "全部" ? "all" : value;
  }

  function refreshActions() {
    const selected = currentDoc && selectedPages.size > 0;
    const ready = canPrint && !checking && (!direct || !!ippUri.value.trim());
    printBtn.disabled = busy || !selected || !ready;
    batchPrintBtn.disabled = busy || !ready || !uploadedDocs.length;
    downloadBtn.disabled = busy || !selected;
    pageRangeInput.setAttribute("aria-invalid", String(!!currentDoc && !selected));
  }

  function saveCurrentDocState() {
    if (currentDoc) {
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = normalizedRange();
      if (jobNameInput) currentDoc.jobName = jobNameInput.value;
    }
  }

  function bindDetails(node, doc) {
    const size = " • " + doc.file_size;
    bind(node, doc.total_pages + (doc.total_pages === 1 ? " page" : " pages") + size, doc.total_pages + " 页" + size);
  }

  function setActiveDocument(doc) {
    if (currentDoc) {
      saveCurrentDocState();
    }

    currentDoc = doc;
    currentPage = 1;

    selectedPages = new Set(doc.selectedPages);
    pageRangeInput.value = doc.pageRange === "all" ? I18n.all() : doc.pageRange;
    clearPreview();
    // Update Print Details
    if (jobNameInput) jobNameInput.value = doc.jobName || doc.clean_title;
    if (docName) docName.textContent = doc.filename;
    if (docDetails) bindDetails(docDetails, doc);

    // Render components
    renderDocQueue();
    renderSidebarThumbnails(doc);
    
    fetchPreview();
    updatePaperEstimate();
  }

  function renderDocQueue() {
    if (!uploadedDocs.length) {
      docQueueSection.style.display = "none";
      if (docPill) docPill.classList.remove("active");
      previewContainer.classList.remove("active");
      dropZone.style.display = "block";
      dropZone.classList.remove("compact");
      if (queueBadge) queueBadge.style.display = "none";
      if (batchPrintBtn) batchPrintBtn.style.display = "none";
      printBtn.disabled = true;
      downloadBtn.disabled = true;
      currentDoc = null;
      clearPreview();
      renderSidebarThumbnails(null);
      updatePaperEstimate();
      return;
    }

    docQueueSection.style.display = "block";
    if (docPill) docPill.classList.remove("active");
    dropZone.classList.add("compact");
    if (queueBadge) {
      queueBadge.style.display = "inline-block";
      bind(queueBadge, `${uploadedDocs.length} file${uploadedDocs.length > 1 ? "s" : ""} in queue`, `队列中有 ${uploadedDocs.length} 个文件`);
    }

    if (batchPrintBtn && batchCountBadge) {
      if (uploadedDocs.length > 1) {
        batchPrintBtn.style.display = "flex";
        batchCountBadge.textContent = uploadedDocs.length;
      } else {
        batchPrintBtn.style.display = "none";
      }
    }

    docQueueList.innerHTML = "";
    uploadedDocs.forEach((doc, idx) => {
      const isActive = currentDoc && doc.doc_id === currentDoc.doc_id;
      const item = document.createElement("div");
      item.className = `doc-queue-item ${isActive ? "active" : ""}`;
      item.innerHTML = `
        <div class="queue-item-meta">
          <svg class="queue-file-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
            <polyline points="14 2 14 8 20 8"></polyline>
          </svg>
          <div class="queue-item-info">
            <div class="queue-item-name" ></div>
            <div class="queue-item-sub"></div>
          </div>
        </div>
        <div class="queue-item-actions">
          ${isActive ? '<span class="queue-active-badge"></span>' : ""}
          <button type="button" class="queue-remove-btn">×</button>
        </div>
      `;

      const label = item.querySelector(".queue-item-name");
      bindDetails(item.querySelector(".queue-item-sub"), doc);
      if (isActive) bind(item.querySelector(".queue-active-badge"), "Active", "当前文件");
      label.textContent = doc.filename;
      label.title = doc.filename;
      item.addEventListener("click", (e) => {
        if (e.target.classList.contains("queue-remove-btn")) return;
        setActiveDocument(doc);
      });

      const removeBtn = item.querySelector(".queue-remove-btn");
      bind(removeBtn, "Remove file", "移除文件", "title");
      removeBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        removeDocument(doc.doc_id);
      });

      docQueueList.appendChild(item);
    });
  }

  function removeDocument(docId) {
    engine.close(docId).catch(() => {});
    uploadedDocs = uploadedDocs.filter(d => d.doc_id !== docId);
    if (currentDoc && currentDoc.doc_id === docId) {
      if (uploadedDocs.length > 0) {
        setActiveDocument(uploadedDocs[0]);
      } else {
        renderDocQueue();
      }
    } else {
      renderDocQueue();
    }
    localHint();
    showToast("Document removed from queue");
  }

  if (removeDocBtn) {
    removeDocBtn.addEventListener("click", () => {
      if (currentDoc) removeDocument(currentDoc.doc_id);
    });
  }

  // =========================================================================
  // 4. Apple-Style Visual Page Selection GUI in Sidebar
  // =========================================================================
  const thumbObserver = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const image = entry.target;
      thumbObserver.unobserve(image);
      if (!image.isConnected) continue;
      engine.submit({op: "thumb", id: image.dataset.doc, page: Number(image.dataset.page)})
        .then(blob => { if (image.isConnected) image.src = engine.url(blob); })
        .catch(err => { if (err.name !== "AbortError") bind(image, "No thumbnail", "无缩略图", "alt"); });
    }
  }, {root: pageThumbnailGallery, rootMargin: "200px"});

  function renderSidebarThumbnails(doc) {
    thumbObserver.disconnect();
    engine.clearThumbnails();
    pageThumbnailGallery.replaceChildren();
    if (!doc || !doc.total_pages) {
      sidebarEmptyState.style.display = "block";
      pageThumbnailGallery.style.display = "none";
      bind(sidebarPageCount, "0 pages", "0 页");
      return;
    }

    sidebarEmptyState.style.display = "none";
    pageThumbnailGallery.style.display = "flex";
    updateSidebarCount();

    for (let p = 1; p <= doc.total_pages; p++) {
      const isSelected = selectedPages.has(p);
      const isPreviewActive = p === currentPage;

      const card = document.createElement("div");
      card.className = `page-thumb-card ${isSelected ? "" : "deselected"} ${isPreviewActive ? "preview-active" : ""}`;
      card.dataset.page = p;

      card.innerHTML = `
        <div class="page-thumb-paper">
          <img data-doc="${doc.doc_id}" data-page="${p}" class="page-thumb-img" loading="lazy">
          <div class="floating-page-pill">
            <div class="pill-check-disc ${isSelected ? "" : "unchecked"}">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <polyline points="20 6 9 17 4 12"></polyline>
              </svg>
            </div>
            <span class="pill-page-text"></span>
          </div>
        </div>
      `;

      // 1. Clicking the floating pill or checkmark toggles whether that page is printed
      const pill = card.querySelector(".floating-page-pill");
      bind(pill, `Toggle Page ${p} inclusion in print job`, `选择或取消第 ${p} 页`, "title");
      bind(pill.querySelector(".pill-page-text"), `Page ${p} of ${doc.total_pages}`, `第 ${p} / ${doc.total_pages} 页`);
      pill.addEventListener("click", (e) => {
        e.stopPropagation();
        togglePageSelection(p, card);
      });

      // 2. Clicking the paper thumbnail switches the live comparison preview to that page
      const paper = card.querySelector(".page-thumb-paper");
      bind(paper, `Click to view Page ${p}`, `查看第 ${p} 页`, "title");
      bind(paper.querySelector("img"), `Page ${p}`, `第 ${p} 页`, "alt");
      paper.addEventListener("click", () => {
        currentPage = p;
        updatePreviewActiveThumbnail();
        fetchPreview();
      });

      pageThumbnailGallery.appendChild(card);
      thumbObserver.observe(card.querySelector(".page-thumb-img"));
    }
  }

  function togglePageSelection(p, card) {
    if (!currentDoc) return;
    if (selectedPages.has(p)) {
      selectedPages.delete(p);
      card.classList.add("deselected");
      const disc = card.querySelector(".pill-check-disc");
      if (disc) disc.classList.add("unchecked");
    } else {
      selectedPages.add(p);
      card.classList.remove("deselected");
      const disc = card.querySelector(".pill-check-disc");
      if (disc) disc.classList.remove("unchecked");
    }

    // Sync with pageRange input text & current doc state
    syncPageRangeFromSet();
    if (currentDoc) {
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = normalizedRange();
    }
    updateSidebarCount();
    updatePaperEstimate();

    // Also navigate preview to this page
    if (currentPage !== p) {
      currentPage = p;
      updatePreviewActiveThumbnail();
      fetchPreview();
    }
  }

  function updateSidebarCount() {
    if (!currentDoc) {
      bind(sidebarPageCount, "0 pages", "0 页");
      return;
    }
    bind(sidebarPageCount, `${selectedPages.size} of ${currentDoc.total_pages} selected`,
      `已选 ${selectedPages.size} / ${currentDoc.total_pages} 页`);
  }

  function updatePreviewActiveThumbnail() {
    const cards = pageThumbnailGallery.querySelectorAll(".page-thumb-card");
    cards.forEach((card) => {
      const p = parseInt(card.dataset.page);
      if (p === currentPage) {
        card.classList.add("preview-active");
      } else {
        card.classList.remove("preview-active");
      }
    });
  }

  function syncPageRangeFromSet() {
    if (!currentDoc) return;
    if (selectedPages.size === currentDoc.total_pages) {
      pageRangeInput.value = I18n.all();
      return;
    }
    if (selectedPages.size === 0) {
      pageRangeInput.value = "";
      return;
    }

    const sorted = Array.from(selectedPages).sort((a, b) => a - b);
    const ranges = [];
    let start = sorted[0];
    let end = sorted[0];

    for (let i = 1; i < sorted.length; i++) {
      if (sorted[i] === end + 1) {
        end = sorted[i];
      } else {
        ranges.push(start === end ? `${start}` : `${start}-${end}`);
        start = sorted[i];
        end = sorted[i];
      }
    }
    ranges.push(start === end ? `${start}` : `${start}-${end}`);
    pageRangeInput.value = ranges.join(", ");
  }

  function syncSetFromPageRangeText() {
    if (!currentDoc) return;
    selectedPages = selectedRange(normalizedRange(), currentDoc.total_pages);

    if (currentDoc) {
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = normalizedRange();
    }

    // Update thumbnail cards
    const cards = pageThumbnailGallery.querySelectorAll(".page-thumb-card");
    cards.forEach((card) => {
      const p = parseInt(card.dataset.page);
      const disc = card.querySelector(".pill-check-disc");
      if (selectedPages.has(p)) {
        card.classList.remove("deselected");
        if (disc) disc.classList.remove("unchecked");
      } else {
        card.classList.add("deselected");
        if (disc) disc.classList.add("unchecked");
      }
    });

    updateSidebarCount();
    updatePaperEstimate();
  }

  if (selectAllPagesBtn) {
    selectAllPagesBtn.addEventListener("click", () => {
      if (!currentDoc) return;
      selectedPages = new Set();
      for (let p = 1; p <= currentDoc.total_pages; p++) selectedPages.add(p);
      pageRangeInput.value = I18n.all();
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = "all";
      const cards = pageThumbnailGallery.querySelectorAll(".page-thumb-card");
      cards.forEach((card) => {
        card.classList.remove("deselected");
        const disc = card.querySelector(".pill-check-disc");
        if (disc) disc.classList.remove("unchecked");
      });
      updateSidebarCount();
      updatePaperEstimate();
    });
  }

  if (deselectAllPagesBtn) {
    deselectAllPagesBtn.addEventListener("click", () => {
      if (!currentDoc) return;
      selectedPages.clear();
      pageRangeInput.value = "";
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = "";
      const cards = pageThumbnailGallery.querySelectorAll(".page-thumb-card");
      cards.forEach((card) => {
        card.classList.add("deselected");
        const disc = card.querySelector(".pill-check-disc");
        if (disc) disc.classList.add("unchecked");
      });
      updateSidebarCount();
      updatePaperEstimate();
    });
  }

  pageRangeInput.addEventListener("input", syncSetFromPageRangeText);

  // =========================================================================
  // 5. Collapsible Advanced Settings (Binding, Collate, N-Up)
  // =========================================================================
  if (advancedSettingsToggle) {
    advancedSettingsToggle.addEventListener("click", () => {
      advancedSettingsCard.classList.toggle("open");
    });
  }

  function updateAdvancedSummary() {
    const bindLabel = currentBinding === "long" ? "Long edge" : "Short edge";
    const collLabel = currentCollate ? "Collate" : "Group";
    const nupLabel = `${currentNup}-Up`;
    bind(advancedSummary, `${bindLabel} • ${collLabel} • ${nupLabel}`,
      `${currentBinding === "long" ? "长边翻转" : "短边翻转"} · ${currentCollate ? "逐份" : "分组"} · 每面 ${currentNup} 页`);
  }

  updateAdvancedSummary();

  // 1. Binding Edge Control
  if (bindingEdgeControl) {
    bindingEdgeControl.querySelectorAll(".segment-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        bindingEdgeControl.querySelectorAll(".segment-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        currentBinding = btn.dataset.binding || "long";
        updateAdvancedSummary();
      });
    });
  }

  // 3. Collate Control
  if (collateControl) {
    collateControl.querySelectorAll(".segment-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        collateControl.querySelectorAll(".segment-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        currentCollate = btn.dataset.collate === "true";
        updateAdvancedSummary();
      });
    });
  }

  // 4. N-Up Pages Per Sheet Control
  if (nupControl) {
    nupControl.querySelectorAll(".segment-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        nupControl.querySelectorAll(".segment-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        currentNup = parseInt(btn.dataset.nup) || 1;
        updateAdvancedSummary();
        updatePaperEstimate();
      });
    });
  }

  // =========================================================================
  // 6. PDF preview
  duplexToggle.addEventListener("change", updatePaperEstimate);
  copiesInput.addEventListener("input", updatePaperEstimate);

  let previewVersion = 0;
  function clearPreview() {
    previewVersion++;
    engine.cancel("preview");
    if (previewImg.src.startsWith("blob:")) URL.revokeObjectURL(previewImg.src);
    previewImg.removeAttribute("src");
    previewContainer.classList.remove("active");
  }

  async function fetchPreview() {
    if (!currentDoc) return;
    const version = ++previewVersion;
    engine.cancel("preview");
    previewBox.style.visibility = "hidden";
    bind(pageStepperLabel, `Rendering page ${currentPage}…`, `正在生成第 ${currentPage} 页预览…`);
    try {
      const result = await engine.submit({op: "preview", id: currentDoc.doc_id,
        page: currentPage});
      if (version !== previewVersion) return;
      if (previewImg.src.startsWith("blob:")) URL.revokeObjectURL(previewImg.src);
      previewImg.src = URL.createObjectURL(result.image);
      await previewImg.decode();
      if (version !== previewVersion) return;
      previewBox.style.visibility = "";
      renderPreview(result);
    } catch (err) {
      if (version === previewVersion) {
        clearPreview();
        showToast(err.message, true);
      }
    }
  }

  function renderPreview(preview) {
    bind(pageStepperLabel, `Page ${preview.page} of ${preview.total_pages}`,
      `第 ${preview.page} 页，共 ${preview.total_pages} 页`);
    
    prevPageBtn.disabled = preview.page <= 1;
    nextPageBtn.disabled = preview.page >= preview.total_pages;
    
    previewContainer.classList.add("active");
  }

  prevPageBtn.addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage--;
      updatePreviewActiveThumbnail();
      fetchPreview();
    }
  });

  nextPageBtn.addEventListener("click", () => {
    if (currentDoc && currentPage < currentDoc.total_pages) {
      currentPage++;
      updatePreviewActiveThumbnail();
      fetchPreview();
    }
  });

  // =========================================================================
  // 7. Paper usage
  // =========================================================================
  function updatePaperEstimate() {
    refreshActions();
    const copies = Math.max(1, Number(copiesInput.value) || 1);
    const printedPages = currentDoc ? selectedPages.size : 0;
    const totalJobPages = printedPages * copies;
    const isDuplex = duplexToggle.checked;
    const sides = Math.ceil(printedPages / currentNup);
    const physicalSheetsUsed = Math.ceil(sides / (isDuplex ? 2 : 1)) * copies;
    const sheetsSaved = totalJobPages - physicalSheetsUsed;

    const trees = (sheetsSaved / 8333.0).toFixed(4);
    bind(metricSheets, `${sheetsSaved} sheets`, `${sheetsSaved} 张`);
    metricTrees.textContent = `${trees}`;

    if (printedPages) {
      bind(propagandaQuote, `${physicalSheetsUsed} sheets for ${copies} copies · ${currentNup} page(s) per side`,
        `${copies} 份共需 ${physicalSheetsUsed} 张纸 · 每面 ${currentNup} 页`);
    } else {
      bind(propagandaQuote, "Select pages to estimate paper use.", "选择页码后可估算用纸量。");
    }
  }

  function jobId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
  }

  async function processSelection(action) {
    if (!currentDoc || busy) return;
    saveCurrentDocState();
    const local = action === "download";
    const status = document.getElementById("jobProgress");
    const docs = action === "batch" ? uploadedDocs : [currentDoc];
    const name = studentNameInput.value.trim();
    if (!local && !direct && !name) {
      showToast("Enter a name or alias.", true);
      studentNameInput.focus();
      return;
    }
    if (!local && (!copiesInput.value || !copiesInput.checkValidity())) {
      copiesInput.reportValidity();
      return;
    }
    const jobs = docs.map(doc => ({
      title: doc.jobName?.trim() || doc.clean_title,
      task: {id: doc.doc_id, pages: doc.pageRange, nup: currentNup},
      count: doc.selectedPages.size,
    }));
    const invalid = jobs.find(job => !job.count);
    if (invalid) {
      showToast("Select valid pages for " + invalid.title + " or remove it first.", true,
        `请为“${invalid.title}”选择有效页码，或先移除该文件。`);
      return;
    }
    const options = {student_name: name, copies: Number(copiesInput.value),
      duplex: duplexToggle.checked, binding: currentBinding, collate: currentCollate};
    const results = [];
    busy = true;
    refreshActions();
    document.querySelector(".main-content").inert = true;
    status.hidden = false;
    try {
      let target;
      if (!local && direct) {
        bind(status, "Checking IPP support…", "正在检查 IPP 支持情况…");
        target = await verifyDirect(true);
        if (!target) return;
      }
      for (const {title, task, count} of jobs) {
        const progress = (i, total) => {
          bind(status, `${title} · Processing page ${i} of ${total}`, `${title} · 正在处理第 ${i} / ${total} 页`);
        };
        try {
          progress(1, count);
          const {blob} = await engine.export(task, progress);
          if (local) {
            const link = document.createElement("a");
            link.href = URL.createObjectURL(blob);
            link.download = title + "_inkyard.pdf";
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 30000);
            return;
          }
          if (target) {
            bind(status, `Sending ${title} directly to the printer…`, `正在将“${title}”直接发送到打印机…`);
            const detail = await DirectIPP.print(target, {...options, job_name: title}, blob);
            results.push({title, ok: true, detail});
            continue;
          }
          bind(status, `Sending ${title} to the print gateway…`, `正在将“${title}”发送到打印服务器…`);
          const meta = {...options, job_id: jobId(), job_name: title, nup: task.nup,
            pages: count, saving: 0};
          const response = await fetch(gateway + "/api/print", {
            method: "POST", redirect: "error", body: blob, headers: {
              "Content-Type": "application/pdf",
              "X-InkYard-Job": encodeURIComponent(JSON.stringify(meta))
            }
          });
          if (response.status === 413) throw Error("PDF too large. Select fewer pages.");
          const result = await response.json();
          if (!response.ok || !result.success) throw Error(result.error || "Submission not confirmed.");
          results.push({title, ok: true, detail: "Sent via " + result.protocol.toUpperCase()});
        } catch (err) {
          const reason = err instanceof TypeError || err instanceof SyntaxError ?
            "Delivery uncertain. Check the printer before retrying." : err.message;
          if (local) showToast(reason, true);
          else results.push({title, ok: false, detail: reason});
        }
      }
      if (!local) {
        const sent = results.filter(item => item.ok).length;
        bind(document.getElementById("resultHeading"), `${sent} of ${results.length} sent`, `已发送 ${sent} / ${results.length} 个任务`);
        document.getElementById("resultDetails").replaceChildren(...results.map(item => {
          const line = document.createElement("p");
          bind(line, item.title + " — " + item.detail, item.title + " — " + zh(item.detail));
          line.classList.toggle("job-error", !item.ok);
          return line;
        }));
        successModal.classList.add("active");
      }
    } finally {
      document.querySelector(".main-content").inert = false;
      status.hidden = true;
      busy = false;
      localHint();
      refreshActions();
    }
  }

  updatePaperEstimate();
  printBtn.addEventListener("click", () => processSelection("print"));
  downloadBtn.addEventListener("click", () => processSelection("download"));
  batchPrintBtn.addEventListener("click", () => processSelection("batch"));

  // 9. Connect Device / QR Code Modal
  // =========================================================================
  if (!heroPortalUrl.textContent.trim()) {
    const here = location.origin + location.pathname;
    heroPortalUrl.textContent = here;
    connectModalUrl.value = here;
    const code = connectModal.querySelector("code");
    if (code) code.textContent = here;
  }

  function renderQrCode(targetUrl) {
    if (!qrCanvasContainer || !window.QRCode) return;
    const url = targetUrl || (heroPortalUrl && heroPortalUrl.textContent.trim().startsWith("http")
      ? heroPortalUrl.textContent.trim()
      : (connectModalUrl && connectModalUrl.value.trim().startsWith("http") ? connectModalUrl.value.trim() : window.location.href));
    if (connectModalUrl && (!connectModalUrl.value || targetUrl)) {
      connectModalUrl.value = url;
    }
    
    qrCanvasContainer.innerHTML = "";
    new window.QRCode(qrCanvasContainer, {
      text: url,
      width: 240,
      height: 240,
      colorDark: "#000000",
      colorLight: "#ffffff",
      correctLevel: (window.QRCode.CorrectLevel && window.QRCode.CorrectLevel.M !== undefined) ? window.QRCode.CorrectLevel.M : 0
    });
  }

  function showConnectModal() {
    let url = (heroPortalUrl && heroPortalUrl.textContent.trim().startsWith("http"))
      ? heroPortalUrl.textContent.trim()
      : (connectModalUrl && connectModalUrl.value.trim().startsWith("http") ? connectModalUrl.value.trim() : window.location.href);
    if (connectModalUrl) connectModalUrl.value = url;
    
    if (!qrCanvasContainer || qrCanvasContainer.children.length === 0) {
      renderQrCode(url);
    }
    connectModal.classList.add("active");
  }

  // Pre-generate QR code on initial page load
  try {
    renderQrCode();
  } catch (e) {
    console.warn("Initial QR render skipped:", e);
  }

  if (openConnectBtn) openConnectBtn.addEventListener("click", showConnectModal);
  if (networkBadge) networkBadge.addEventListener("click", () => {
    const url = heroPortalUrl ? heroPortalUrl.textContent.trim() : window.location.href;
    if (!navigator.clipboard) return showConnectModal();
    navigator.clipboard.writeText(url).then(() => {
      showToast("Portal link copied to clipboard!");
    }).catch(() => {
      showConnectModal();
    });
  });

  if (closeConnectModalBtn) closeConnectModalBtn.addEventListener("click", () => {
    connectModal.classList.remove("active");
  });

  if (copyUrlBtn) copyUrlBtn.addEventListener("click", async () => {
    if (connectModalUrl) {
      connectModalUrl.select();
      try {
        await navigator.clipboard.writeText(connectModalUrl.value);
        showToast("Portal link copied to clipboard!");
      } catch {
        showToast("Copy the selected link manually.", false, "请手动复制已选中的网址。");
      }
    }
  });

  if (printPosterBtn) printPosterBtn.addEventListener("click", () => {
    window.print();
  });

  // =========================================================================
  // 11. Modal Closers & Toast
  // =========================================================================
  if (closeModalBtn) closeModalBtn.addEventListener("click", () => successModal.classList.remove("active"));
  
  closeStatsBtn.addEventListener("click", () => statsModal.classList.remove("active"));

  if (openStatsBtn) {
    openStatsBtn.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/stats");
        const stats = await res.json();
        document.getElementById("statTotalJobs").textContent = stats.total_jobs;
        document.getElementById("statTotalPages").textContent = stats.total_pages;
        document.getElementById("statSheetsSaved").textContent = stats.total_sheets_saved;
        document.getElementById("statTreesSaved").textContent = stats.trees_saved;
        document.getElementById("statDuplexRate").textContent = `${stats.duplex_adoption_rate}%`;
        statsModal.classList.add("active");
      } catch (e) {
        showToast("Failed to load statistics", true);
      }
    });
  }

  // =========================================================================
  // 12. Easter Egg: Marquant Vahram Handwritten Signature Card
  // =========================================================================
  const easterEggModal = document.getElementById("easterEggModal");
  const closeEasterEggBtn = document.getElementById("closeEasterEggBtn");
  const brandLogo = document.getElementById("brandLogo");

  function triggerEasterEgg() {
    if (!easterEggModal) return;
    easterEggModal.classList.add("active");
    spawnEasterConfetti();
  }

  function closeEasterEgg() {
    if (easterEggModal) easterEggModal.classList.remove("active");
  }

  if (closeEasterEggBtn) closeEasterEggBtn.addEventListener("click", closeEasterEgg);
  if (easterEggModal) {
    easterEggModal.addEventListener("click", (e) => {
      if (e.target === easterEggModal) closeEasterEgg();
    });
  }

  // Easter Egg Trigger 1: Click "InkYard" brand logo 5 times within 3 seconds
  let brandClickCount = 0;
  let brandClickTimer = null;
  if (brandLogo) {
    brandLogo.style.cursor = "pointer";
    brandLogo.addEventListener("click", () => {
      brandClickCount++;
      clearTimeout(brandClickTimer);
      brandClickTimer = setTimeout(() => {
        brandClickCount = 0;
      }, 3000);
      if (brandClickCount >= 5) {
        brandClickCount = 0;
        triggerEasterEgg();
      }
    });
  }

  // Easter Egg Trigger 2: Secret typing sequence "marquant"
  let secretKeyBuffer = "";
  window.addEventListener("keydown", (e) => {
    // Escape key closes modals
    if (e.key === "Escape") {
      closeEasterEgg();
      if (connectModal) connectModal.classList.remove("active");
      if (successModal) successModal.classList.remove("active");
      if (statsModal) statsModal.classList.remove("active");
      return;
    }

    // Don't intercept typing when filling in forms
    const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea" || tag === "select") return;

    if (e.key && e.key.length === 1) {
      secretKeyBuffer += e.key.toLowerCase();
      if (secretKeyBuffer.length > 20) {
        secretKeyBuffer = secretKeyBuffer.slice(-20);
      }
      if (secretKeyBuffer.endsWith("marquant")) {
        secretKeyBuffer = "";
        triggerEasterEgg();
      }
    }
  });

  // Confetti particles generator
  function spawnEasterConfetti() {
    const colors = ["#0071e3", "#34c759", "#ff9500", "#ff2d55", "#af52de", "#5856d6", "#ffcc00"];
    for (let i = 0; i < 40; i++) {
      const p = document.createElement("div");
      p.className = "confetti-particle";
      p.style.backgroundColor = colors[Math.floor(Math.random() * colors.length)];
      p.style.left = `${Math.random() * 95}vw`;
      p.style.top = `${Math.random() * 30 + 10}vh`;
      p.style.animationDuration = `${1.5 + Math.random() * 2}s`;
      p.style.animationDelay = `${Math.random() * 0.4}s`;
      p.style.transform = `rotate(${Math.random() * 360}deg)`;
      document.body.appendChild(p);
      setTimeout(() => p.remove(), 4000);
    }
  }

  let toastTimer;
  function showToast(msg, isError = false, cn = zh(msg)) {
    if (!toast) return;
    bind(toast, msg, cn);
    toast.style.background = isError ? "rgba(255, 59, 48, 0.95)" : "rgba(29, 29, 31, 0.95)";
    toast.classList.add("active");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("active"), 4800);
  }
});
