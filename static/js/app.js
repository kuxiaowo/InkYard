/**
 * Printer InkSaver - Frontend Application Logic
 * Apple-style minimalist UI, visual page selection sidebar, multi-file queue,
 * collapsible advanced settings, dark mode manual toggle, and Canon printer dispatch.
 */

document.addEventListener("DOMContentLoaded", () => {
  // State
  let uploadedDocs = [];
  let currentDoc = null;
  let currentPage = 1;
  let currentMode = "eco";
  let selectedPages = new Set(); // 1-indexed page numbers
  
  // Advanced Settings State
  let currentBinding = "long"; // "long" | "short"
  let currentCollate = true;
  let currentInvertColor = false;
  let currentNup = 1; // 1 | 2 | 4

  const engine = new DocumentQueue();
  const localStatus = document.getElementById("localStatus");
  const accessCode = document.getElementById("accessCode");
  let busy = false;
  let canPrint = false;
  let adsList = [];
  let currentAdIndex = 0;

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
  const origImg = document.getElementById("origImg");
  const procImg = document.getElementById("procImg");
  const splitSlider = document.getElementById("splitSlider");
  const pageStepperLabel = document.getElementById("pageStepperLabel");
  const prevPageBtn = document.getElementById("prevPageBtn");
  const nextPageBtn = document.getElementById("nextPageBtn");
  const inkSavedBadge = document.getElementById("inkSavedBadge");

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
  const invertColorToggle = document.getElementById("invertColorToggle");
  const collateControl = document.getElementById("collateControl");
  const nupControl = document.getElementById("nupControl");

  // Elements - Eco Ticker
  const metricInk = document.getElementById("metricInk");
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

  const adModal = document.getElementById("adModal");
  const openAdModalBtn = document.getElementById("openAdModalBtn");
  const closeAdModalBtn = document.getElementById("closeAdModalBtn");
  const submitAdBtn = document.getElementById("submitAdBtn");
  const newAdTitle = document.getElementById("newAdTitle");
  const newAdTagline = document.getElementById("newAdTagline");
  const newAdDesc = document.getElementById("newAdDesc");
  const newAdContact = document.getElementById("newAdContact");
  const newAdBadge = document.getElementById("newAdBadge");
  const adBadge = document.getElementById("adBadge");
  const adTitle = document.getElementById("adTitle");
  const adTagline = document.getElementById("adTagline");
  const adDesc = document.getElementById("adDesc");
  const adContact = document.getElementById("adContact");
  const prevAdBtn = document.getElementById("prevAdBtn");
  const nextAdBtn = document.getElementById("nextAdBtn");

  // =========================================================================
  // 1. Theme Management (Light / Dark / Auto Manual Switcher)
  // =========================================================================
  function applyTheme(theme) {
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.setAttribute("data-theme", "auto");
    }
    localStorage.setItem("inkyard_theme", theme);
    localStorage.setItem("inksaver_theme", theme);
    
    // Update theme switcher buttons
    [themeLightBtn, themeDarkBtn, themeAutoBtn].forEach(btn => {
      if (btn) btn.classList.remove("active");
    });
    if (theme === "light" && themeLightBtn) themeLightBtn.classList.add("active");
    else if (theme === "dark" && themeDarkBtn) themeDarkBtn.classList.add("active");
    else if (themeAutoBtn) themeAutoBtn.classList.add("active");
  }

  const savedTheme = localStorage.getItem("inkyard_theme") || localStorage.getItem("inksaver_theme") || "auto";
  applyTheme(savedTheme);

  if (themeLightBtn) themeLightBtn.addEventListener("click", () => applyTheme("light"));
  if (themeDarkBtn) themeDarkBtn.addEventListener("click", () => applyTheme("dark"));
  if (themeAutoBtn) themeAutoBtn.addEventListener("click", () => applyTheme("auto"));

  // =========================================================================
  // 2. Student Name & Network Portal Info
  // =========================================================================
  // Printer status polling
  async function checkStatus() {
    try {
      const res = await fetch("/api/printer_status");
      const data = await res.json();
      canPrint = data.enabled;
      printerIpInput.value = data.ip || "Local processing only";
      printerStatusDot.classList.toggle("offline", !data.online);
      printerStatusText.textContent = !canPrint ? "Local only" :
        data.online ? "Printer reachable" : "Printer unavailable";
    } catch {
      canPrint = false;
      printerStatusDot.classList.add("offline");
      printerStatusText.textContent = "Gateway offline";
    }
    refreshActions();
  }
  checkStatus();
  setInterval(() => { if (!document.hidden) checkStatus(); }, 15000);

  // =========================================================================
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
    let notice = "";
    try {
      for (const file of files) {
        localStatus.textContent = engine.worker ? "Opening " + file.name + " locally…" :
          "Loading the local document engine (about 46 MB on first use)…";
        try {
          const doc = await engine.submit({op: "open", file});
          doc.filename = file.name;
          doc.clean_title = file.name.replace(/\.[^.]+$/, "");
          doc.file_size = (doc.size / 1024).toFixed(0) + " KB";
          doc.selectedPages = selectedRange("all", doc.total_pages);
          doc.pageRange = "all";
          doc.approximate = /\.(docx|pptx|pages)$/i.test(file.name);
          uploadedDocs.push(doc);
          if (!currentDoc) setActiveDocument(doc);
          else renderDocQueue();
        } catch (err) {
          notice = file.name + " · " + err.message;
          showToast(notice, true);
        }
      }
    } finally {
      busy = false;
      localStatus.textContent = notice || localHint();
      refreshActions();
    }
  }

  function localHint() {
    if (uploadedDocs.some(doc => doc.approximate)) {
      return "Office and Pages previews may omit formatting or content. Check every page or open a PDF export.";
    }
    return "Files stay on this device until you send a print job.";
  }

  function refreshActions() {
    const selected = currentDoc && selectedPages.size > 0;
    printBtn.disabled = busy || !selected || !canPrint;
    batchPrintBtn.disabled = busy || !canPrint;
    downloadBtn.disabled = busy || !selected;
    pageRangeInput.setAttribute("aria-invalid", String(!!currentDoc && !selected));
  }

  function saveCurrentDocState() {
    if (currentDoc) {
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = pageRangeInput.value;
      if (jobNameInput) currentDoc.jobName = jobNameInput.value;
    }
  }

  function setActiveDocument(doc) {
    if (currentDoc) {
      saveCurrentDocState();
    }

    currentDoc = doc;
    currentPage = 1;

    selectedPages = new Set(doc.selectedPages);
    pageRangeInput.value = doc.pageRange;
    clearPreview();
    // Update Print Details
    if (jobNameInput) jobNameInput.value = doc.jobName || doc.clean_title;
    if (docName) docName.textContent = doc.filename;
    if (docDetails) docDetails.textContent = `${doc.total_pages} Page${doc.total_pages > 1 ? "s" : ""} • ${doc.file_size}`;
    
    // Render components
    renderDocQueue();
    renderSidebarThumbnails(doc);
    
    fetchPreview();
    updateEcoTicker();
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
      updateEcoTicker();
      return;
    }

    docQueueSection.style.display = "block";
    if (docPill) docPill.classList.remove("active");
    dropZone.classList.add("compact");
    if (queueBadge) {
      queueBadge.style.display = "inline-block";
      queueBadge.textContent = `${uploadedDocs.length} file${uploadedDocs.length > 1 ? "s" : ""} in queue`;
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
            <div class="queue-item-sub">${doc.total_pages} page${doc.total_pages > 1 ? "s" : ""} • ${doc.file_size}</div>
          </div>
        </div>
        <div class="queue-item-actions">
          ${isActive ? '<span class="queue-active-badge">Active</span>' : ""}
          <button type="button" class="queue-remove-btn" title="Remove file" data-id="${doc.doc_id}">×</button>
        </div>
      `;

      const label = item.querySelector(".queue-item-name");
      label.textContent = doc.filename;
      label.title = doc.filename;
      item.addEventListener("click", (e) => {
        if (e.target.classList.contains("queue-remove-btn")) return;
        setActiveDocument(doc);
      });

      const removeBtn = item.querySelector(".queue-remove-btn");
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
    localStatus.textContent = localHint();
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
        .catch(err => { if (err.name !== "AbortError") image.alt = "No thumbnail"; });
    }
  }, {root: pageThumbnailGallery, rootMargin: "200px"});

  function renderSidebarThumbnails(doc) {
    thumbObserver.disconnect();
    engine.clearThumbnails();
    pageThumbnailGallery.replaceChildren();
    if (!doc || !doc.total_pages) {
      sidebarEmptyState.style.display = "block";
      pageThumbnailGallery.style.display = "none";
      sidebarPageCount.textContent = "0 pages";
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
        <div class="page-thumb-paper" title="Click to view Page ${p}">
          <img data-doc="${doc.doc_id}" data-page="${p}" class="page-thumb-img" alt="Page ${p}" loading="lazy">
          <div class="floating-page-pill" title="Toggle Page ${p} inclusion in print job">
            <div class="pill-check-disc ${isSelected ? "" : "unchecked"}">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <polyline points="20 6 9 17 4 12"></polyline>
              </svg>
            </div>
            <span class="pill-page-text">Page ${p} of ${doc.total_pages}</span>
          </div>
        </div>
      `;

      // 1. Clicking the floating pill or checkmark toggles whether that page is printed
      const pill = card.querySelector(".floating-page-pill");
      pill.addEventListener("click", (e) => {
        e.stopPropagation();
        togglePageSelection(p, card);
      });

      // 2. Clicking the paper thumbnail switches the live comparison preview to that page
      const paper = card.querySelector(".page-thumb-paper");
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
      currentDoc.pageRange = pageRangeInput.value;
    }
    updateSidebarCount();
    updateEcoTicker();

    // Also navigate preview to this page
    if (currentPage !== p) {
      currentPage = p;
      updatePreviewActiveThumbnail();
      fetchPreview();
    }
  }

  function updateSidebarCount() {
    if (!currentDoc) {
      sidebarPageCount.textContent = "0 pages";
      return;
    }
    sidebarPageCount.textContent = `${selectedPages.size} of ${currentDoc.total_pages} selected`;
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
      pageRangeInput.value = "all";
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
    selectedPages = selectedRange(pageRangeInput.value, currentDoc.total_pages);

    if (currentDoc) {
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = pageRangeInput.value;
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
    updateEcoTicker();
  }

  if (selectAllPagesBtn) {
    selectAllPagesBtn.addEventListener("click", () => {
      if (!currentDoc) return;
      selectedPages = new Set();
      for (let p = 1; p <= currentDoc.total_pages; p++) selectedPages.add(p);
      pageRangeInput.value = "all";
      currentDoc.selectedPages = new Set(selectedPages);
      currentDoc.pageRange = "all";
      const cards = pageThumbnailGallery.querySelectorAll(".page-thumb-card");
      cards.forEach((card) => {
        card.classList.remove("deselected");
        const disc = card.querySelector(".pill-check-disc");
        if (disc) disc.classList.remove("unchecked");
      });
      updateSidebarCount();
      updateEcoTicker();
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
      updateEcoTicker();
    });
  }

  pageRangeInput.addEventListener("input", syncSetFromPageRangeText);

  // =========================================================================
  // 5. Collapsible Advanced Settings (Binding, Invert Color, Collate, N-Up)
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
    const invLabel = currentInvertColor ? " • Negative" : "";
    advancedSummary.textContent = `${bindLabel} • ${collLabel} • ${nupLabel}${invLabel}`;
  }

  // Ensure Inverse Color defaults to false / unchecked on page load
  if (invertColorToggle) {
    invertColorToggle.checked = false;
    currentInvertColor = false;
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

  // 2. Inverse Color Toggle
  if (invertColorToggle) {
    invertColorToggle.addEventListener("change", async (e) => {
      currentInvertColor = e.target.checked;
      updateAdvancedSummary();
      await fetchPreview(); // Refresh comparison preview immediately
      if (currentInvertColor && currentDoc) {
        // If current preview is available and has light background, show intelligent notification
        if (currentDoc.preview && currentDoc.preview.is_dark_bg === false) {
          showToast("Smart Protection: Document has a light background. White paper kept pure white to save ink! (浅色文档智能保护：自动保持纯白背景)");
        }
      }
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
        updateEcoTicker();
      });
    });
  }

  // =========================================================================
  // 6. Live Before/After Preview & Mode Selector
  // =========================================================================
  document.querySelectorAll(".mode-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll(".mode-card").forEach((c) => c.classList.remove("active"));
      card.classList.add("active");
      currentMode = card.dataset.mode;
      fetchPreview();
      updateEcoTicker();
    });
  });

  duplexToggle.addEventListener("change", updateEcoTicker);
  copiesInput.addEventListener("input", updateEcoTicker);

  let previewVersion = 0;
  function clearPreview() {
    previewVersion++;
    engine.cancel("preview");
    for (const img of [origImg, procImg]) {
      if (img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
      img.removeAttribute("src");
    }
    previewContainer.classList.remove("active");
  }

  async function fetchPreview() {
    if (!currentDoc) return;
    const version = ++previewVersion;
    engine.cancel("preview");
    previewBox.style.visibility = "hidden";
    pageStepperLabel.textContent = "Rendering page " + currentPage + "…";
    try {
      const result = await engine.submit({op: "preview", id: currentDoc.doc_id,
        page: currentPage, mode: currentMode, invert: currentInvertColor});
      if (version !== previewVersion) return;
      currentDoc.preview = { is_dark_bg: result.is_dark_bg, saving: result.ink_saved_pct };
      updateEcoTicker();
      for (const [image, blob] of [[origImg, result.original], [procImg, result.processed]]) {
        if (image.src.startsWith("blob:")) URL.revokeObjectURL(image.src);
        image.src = URL.createObjectURL(blob);
      }
      await Promise.all([origImg.decode(), procImg.decode()]);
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
    pageStepperLabel.textContent = `Page ${preview.page} of ${preview.total_pages}`;
    inkSavedBadge.textContent = `${preview.ink_saved_pct}% Ink Spared`;
    
    prevPageBtn.disabled = preview.page <= 1;
    nextPageBtn.disabled = preview.page >= preview.total_pages;
    
    previewContainer.classList.add("active");
    splitSlider.value = 50;
    if (previewBox) {
      previewBox.style.setProperty("--split-pos", "50%");
    }
  }

  splitSlider.addEventListener("input", (e) => {
    const val = e.target.value;
    if (previewBox) {
      previewBox.style.setProperty("--split-pos", `${val}%`);
    }
  });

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
  // 7. Eco-Ticker & Sustainability Propaganda Calculations
  // =========================================================================
  function updateEcoTicker() {
    refreshActions();
    const copies = Math.max(1, Number(copiesInput.value) || 1);
    const printedPages = currentDoc ? selectedPages.size : 0;
    const totalJobPages = printedPages * copies;
    const isDuplex = duplexToggle.checked;
    const sides = Math.ceil(printedPages / currentNup);
    const physicalSheetsUsed = Math.ceil(sides / (isDuplex ? 2 : 1)) * copies;
    const sheetsSaved = totalJobPages - physicalSheetsUsed;

    const modePctMap = {
      normal: 0.0,
      eco: 25.0,
      matrix: 50.0,
      slide_clean: 60.0,
      line_art: 75.0
    };
    const pct = currentDoc?.preview?.saving ?? modePctMap[currentMode];
    
    const inkSavedMl = (totalJobPages * 0.05 * (pct / 100.0)).toFixed(2);
    const trees = (sheetsSaved / 8333.0).toFixed(4);

    metricInk.textContent = `~${inkSavedMl} mL`;
    metricSheets.textContent = `${sheetsSaved} sheets`;
    metricTrees.textContent = `${trees}`;

    propagandaQuote.textContent = printedPages ?
      physicalSheetsUsed + " sheets for " + copies + " copies · " + currentNup + " page(s) per side" :
      "Select pages to estimate paper use.";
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
    const token = accessCode.value.trim();
    if (!local && (!name || !token || !copiesInput.value || !copiesInput.checkValidity())) {
      showToast("Enter a name, print access code and a valid number of copies.", true);
      (!name ? studentNameInput : !token ? accessCode : copiesInput).focus();
      return;
    }
    const jobs = docs.map(doc => ({
      title: doc.jobName?.trim() || doc.clean_title,
      task: {id: doc.doc_id, mode: currentMode, pages: doc.pageRange,
        invert: currentInvertColor, nup: currentNup},
      count: doc.selectedPages.size,
    }));
    const invalid = jobs.find(job => !job.count);
    if (invalid) {
      showToast("Select valid pages for " + invalid.title + " or remove it first.", true);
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
      for (const {title, task, count} of jobs) {
        const progress = (i, total) => {
          status.textContent = title + " · Processing page " + i + " of " + total;
        };
        try {
          progress(1, count);
          const {blob, metrics} = await engine.export(task, progress);
          if (local) {
            const link = document.createElement("a");
            link.href = URL.createObjectURL(blob);
            link.download = title + "_" + task.mode + "_inkyard.pdf";
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 30000);
            return;
          }
          status.textContent = "Sending " + title + " to the print gateway…";
          const meta = {...options, job_id: jobId(), job_name: title, nup: task.nup,
            pages: count, saving: metrics.avg_ink_saved_pct};
          const response = await fetch("/api/print", {
            method: "POST", body: blob, headers: {
              "Content-Type": "application/pdf",
              "Authorization": "Bearer " + token,
              "X-InkYard-Job": encodeURIComponent(JSON.stringify(meta))
            }
          });
          if ([401,403].includes(response.status)) throw Error("Check the print access code.");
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
        document.getElementById("resultHeading").textContent = sent + " of " + results.length + " sent";
        document.getElementById("resultDetails").replaceChildren(...results.map(item => {
          const line = document.createElement("p");
          line.textContent = item.title + " — " + item.detail;
          line.classList.toggle("job-error", !item.ok);
          return line;
        }));
        successModal.classList.add("active");
      }
    } finally {
      document.querySelector(".main-content").inert = false;
      status.hidden = true;
      busy = false;
      localStatus.textContent = localHint();
      refreshActions();
    }
  }

  updateEcoTicker();
  printBtn.addEventListener("click", () => processSelection("print"));
  downloadBtn.addEventListener("click", () => processSelection("download"));
  batchPrintBtn.addEventListener("click", () => processSelection("batch"));

  // 9. Connect Device / QR Code Modal
  // =========================================================================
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
    navigator.clipboard.writeText(url).then(() => {
      showToast("Portal link copied to clipboard!");
    }).catch(() => {
      showConnectModal();
    });
  });

  if (closeConnectModalBtn) closeConnectModalBtn.addEventListener("click", () => {
    connectModal.classList.remove("active");
  });

  if (copyUrlBtn) copyUrlBtn.addEventListener("click", () => {
    if (connectModalUrl) {
      connectModalUrl.select();
      navigator.clipboard.writeText(connectModalUrl.value);
      showToast("Portal link copied to clipboard!");
    }
  });

  if (printPosterBtn) printPosterBtn.addEventListener("click", () => {
    window.print();
  });

  // =========================================================================
  // 10. Student Announcements / Campus Notice Board
  // =========================================================================
  async function loadAds() {
    try {
      const res = await fetch("/api/ads");
      if (res.ok) {
        adsList = await res.json();
        currentAdIndex = 0;
        renderCurrentAd();
      }
    } catch (e) {
      console.warn("Could not load student ads:", e);
    }
  }

  function renderCurrentAd() {
    if (!adsList || adsList.length === 0) return;
    const ad = adsList[currentAdIndex % adsList.length];
    if (adBadge) adBadge.textContent = ad.badge || "Club Notice";
    if (adTitle) adTitle.textContent = ad.title;
    if (adTagline) adTagline.textContent = ad.tagline || "";
    if (adDesc) adDesc.textContent = ad.desc || "";
    if (adContact) adContact.textContent = `Contact: ${ad.contact || "@school"}`;
  }

  if (prevAdBtn) prevAdBtn.addEventListener("click", () => {
    if (adsList.length > 0) {
      currentAdIndex = (currentAdIndex - 1 + adsList.length) % adsList.length;
      renderCurrentAd();
    }
  });

  if (nextAdBtn) nextAdBtn.addEventListener("click", () => {
    if (adsList.length > 0) {
      currentAdIndex = (currentAdIndex + 1) % adsList.length;
      renderCurrentAd();
    }
  });

  setInterval(() => {
    if (adsList.length > 1) {
      currentAdIndex = (currentAdIndex + 1) % adsList.length;
      renderCurrentAd();
    }
  }, 14000);

  loadAds();

  if (openAdModalBtn) openAdModalBtn.addEventListener("click", () => adModal.classList.add("active"));
  if (closeAdModalBtn) closeAdModalBtn.addEventListener("click", () => adModal.classList.remove("active"));

  if (submitAdBtn) {
    submitAdBtn.addEventListener("click", async () => {
      const title = newAdTitle.value.trim();
      if (!title) {
        newAdTitle.focus();
        showToast("Please enter an event or project title!", true);
        return;
      }

      const payload = {
        title: title,
        tagline: newAdTagline.value.trim(),
        desc: newAdDesc.value.trim(),
        contact: newAdContact.value.trim() || "@campus",
        badge: newAdBadge.value
      };

      submitAdBtn.disabled = true;
      submitAdBtn.textContent = "Publishing...";

      try {
        const res = await fetch("/api/ads", {
          method: "POST",
          headers: { "Content-Type": "application/json", "Authorization": "Bearer " + accessCode.value.trim() },
          body: JSON.stringify(payload)
        });
        const data = await res.json().catch(() => ({error: "Enter a print access code in Print Details."}));
        submitAdBtn.disabled = false;
        submitAdBtn.textContent = "Publish Notice";

        if (res.ok) {
          adsList.unshift(data);
          currentAdIndex = 0;
          renderCurrentAd();
          adModal.classList.remove("active");
          newAdTitle.value = "";
          newAdTagline.value = "";
          newAdDesc.value = "";
          newAdContact.value = "";
          showToast("Notice posted to campus community board!");
        } else {
          showToast(data.error || "Failed to post notice", true);
        }
      } catch (e) {
        submitAdBtn.disabled = false;
        submitAdBtn.textContent = "Publish Notice";
        showToast("Error posting notice: " + e.message, true);
      }
    });
  }

  // =========================================================================
  // 11. Modal Closers & Toast
  // =========================================================================
  if (closeModalBtn) closeModalBtn.addEventListener("click", () => successModal.classList.remove("active"));
  
  if (openStatsBtn) {
    openStatsBtn.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/stats");
        const stats = await res.json();
        document.getElementById("statTotalJobs").textContent = stats.total_jobs;
        document.getElementById("statTotalPages").textContent = stats.total_pages;
        document.getElementById("statSheetsSaved").textContent = stats.total_sheets_saved;
        document.getElementById("statInkSaved").textContent = `${stats.total_ink_saved_ml} mL`;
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
      if (adModal) adModal.classList.remove("active");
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
  function showToast(msg, isError = false) {
    if (!toast) return;
    toast.textContent = msg;
    toast.style.background = isError ? "rgba(255, 59, 48, 0.95)" : "rgba(29, 29, 31, 0.95)";
    toast.classList.add("active");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("active"), 4800);
  }
});
