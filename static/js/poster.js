// Loaded only for poster printing or download. Keep text and icons vector and use the fixed poster QR.
import {PDFDocument, StandardFonts, PageSizes, rgb} from "../runtime/pdf-lib-1.17.1/dist/pdf-lib.esm.min.js";

export async function createPoster(canvas, domain, campus, paper) {
  if (!canvas || !canvas.width || !domain) throw Error("Missing QR code");
  const pdf = await PDFDocument.create();
  pdf.setTitle("InkYard QR Poster");
  const page = pdf.addPage(PageSizes[paper]);
  const regular = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  const qr = await pdf.embedPng(canvas.toDataURL("image/png"));
  const ink = rgb(.067, .118, .204), blue = rgb(.075, .353, .835), muted = rgb(.26, .31, .41);
  // Position in A4 points measured from the top. A3 uses the same proportions.
  const scale = page.getWidth() / 595;
  const y = top => page.getHeight() - top * scale;
  const center = 297.5;
  const read = selector => document.querySelector(selector).textContent.trim();
  function text(label, x, top, size, font = regular, color = ink, max = 505) {
    size = Math.min(size, max / font.widthOfTextAtSize(label, 1));
    const left = x - font.widthOfTextAtSize(label, size) / 2;
    page.drawText(label, {x: left * scale, y: y(top), size: size * scale, font, color});
  }
  function line(x1, top1, x2, top2, thickness, color) {
    page.drawLine({start: {x: x1 * scale, y: y(top1)}, end: {x: x2 * scale, y: y(top2)},
      thickness: thickness * scale, color});
  }

  // The masthead uses the same filled printer silhouette as the navigation bar.
  const logo = {x: 48 * scale, y: y(41), scale, borderWidth: 2 * scale, borderColor: ink, color: ink};
  page.drawSvgPath(document.querySelector(".poster-masthead path").getAttribute("d"), logo);
  page.drawSvgPath("M6 9V2H18V9 M6 14H18V22H6Z", logo);
  text("InkYard", 120, 62, 22, bold);
  text("×", 177, 60, 18, regular, muted);
  const mark = document.querySelector(".poster-masthead .partner-icon");
  for (const path of mark.querySelectorAll("path")) {
    page.drawSvgPath(path.getAttribute("d"), {
      x: 193 * scale, y: y(40), scale: scale * 26 / 64, color: rgb(49/255, 87/255, 213/255)
    });
  }
  text("NetHub", 265, 62, 22, bold);
  text(read(".poster-caption"), 487, 61, 14, bold);
  line(48, 82, 547, 82, 1.4, ink);
  text(domain, center, 158, 52, bold, blue, 499);
  const heading = read(".poster-heading h1 span") + " ";
  const left = center - bold.widthOfTextAtSize(heading + "PDF", 32) / 2;
  const split = left + bold.widthOfTextAtSize(heading, 32);
  text(heading, (left + split) / 2, 219, 32, bold);
  text("PDF", (split + 595 - left) / 2, 219, 32, bold, blue);
  text(read(".poster-heading p"), center, 250, 15, regular, muted);
  for (const dx of [-1, 1]) {
    for (const dy of [-1, 1]) {
      const x = center + dx * 169, top = 461 + dy * 169;
      page.drawSvgPath(`M${-dx * 42} 0 H${-dx * 16} Q0 0 0 ${-dy * 16} V${-dy * 42}`,
        {x: x * scale, y: y(top), scale, borderColor: blue, borderWidth: 3 * scale});
    }
  }
  page.drawImage(qr, {x: (center - 125) * scale, y: y(586), width: 250 * scale, height: 250 * scale});
  text("Campus link   " + campus, center, 664, 14, regular, muted);
  line(48, 700, 547, 700, .8, rgb(.66, .72, .8));

  document.querySelectorAll(".poster-steps > div").forEach((step, i) => {
    const x = center + (i - 1) * 166;
    page.drawSvgPath(step.querySelector("path").getAttribute("d"), {
      x: (x - 13) * scale, y: y(726), scale: scale * 26 / 32,
      borderColor: blue, borderWidth: 2 * scale
    });
    if (!i) page.drawCircle({x: x * scale, y: y(747), size: 1.7 * scale, color: blue});
    if (i) {
      page.drawSvgPath("M-7 0H7M2 -5L7 0L2 5", {x: (x - 83) * scale, y: y(745),
        scale, borderColor: muted, borderWidth: 1.3 * scale});
    }
    text(step.querySelector("span").textContent, x, 775, 14, bold, ink, 152);
  });
  return new Blob([await pdf.save({useObjectStreams: false})], {type: "application/pdf"});
}
