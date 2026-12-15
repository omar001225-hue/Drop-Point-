// The browser's built-in canvas lets people draw with a mouse, pen or finger.
// The drawing stays on this device until Share Drawing sends it as a PNG file.
function setupWhiteboard(container, whenShared) {
  container.innerHTML =
    '<div class="wb-toolbar">' +
    '  <div class="wb-colours" aria-label="Pen colour">' +
    '    <button type="button" class="wb-swatch on" data-colour="#17131d" aria-label="Black" title="Black"></button>' +
    '    <button type="button" class="wb-swatch" data-colour="#4a0b86" aria-label="Purple" title="Purple"></button>' +
    '    <button type="button" class="wb-swatch" data-colour="#b51f38" aria-label="Red" title="Red"></button>' +
    '    <label class="wb-custom-colour" title="Choose a custom colour"><input type="color" value="#17131d" aria-label="Custom pen colour"></label>' +
    '  </div>' +
    '  <div class="wb-controls">' +
    '    <label class="wb-size-label">Size <input type="range" min="1" max="30" value="4" aria-label="Brush size"></label>' +
    '    <button type="button" data-tool="eraser" class="wb-tool-button">Eraser</button>' +
    '    <button type="button" data-act="clear" class="wb-tool-button">Clear</button>' +
    '  </div>' +
    '</div>' +
    '<canvas class="wb-canvas" width="1280" height="800" aria-label="Whiteboard drawing area"></canvas>' +
    '<div class="wb-footer">' +
    '  <span class="wb-hint">Draw with your mouse, finger, or stylus.</span>' +
    '  <button type="button" data-act="share" class="primary wb-share-button">Share Drawing</button>' +
    '</div>';

  const canvas = container.querySelector("canvas");
  const pen = canvas.getContext("2d");
  const colourPicker = container.querySelector("input[type=color]");
  const sizeSlider = container.querySelector("input[type=range]");
  const swatches = container.querySelectorAll("[data-colour]");
  const eraserButton = container.querySelector("[data-tool=eraser]");
  const clearButton = container.querySelector("[data-act=clear]");
  const shareButton = container.querySelector("[data-act=share]");

  let currentTool = "pen";
  let isDrawing = false;
  let lastPoint = null;

  function makeBoardWhite() {
    pen.fillStyle = "#ffffff";
    pen.fillRect(0, 0, canvas.width, canvas.height);
  }

  makeBoardWhite();
  pen.lineCap = "round";
  pen.lineJoin = "round";

  function getPoint(event) {
    const box = canvas.getBoundingClientRect();
    return {
      x: (event.clientX - box.left) * (canvas.width / box.width),
      y: (event.clientY - box.top) * (canvas.height / box.height)
    };
  }

  function drawLine(fromPoint, toPoint) {
    pen.strokeStyle = currentTool === "eraser" ? "#ffffff" : colourPicker.value;
    pen.lineWidth = currentTool === "eraser" ? Number(sizeSlider.value) * 3 : Number(sizeSlider.value);
    pen.beginPath();
    pen.moveTo(fromPoint.x, fromPoint.y);
    pen.lineTo(toPoint.x, toPoint.y);
    pen.stroke();
  }

  function usePen() {
    currentTool = "pen";
    eraserButton.classList.remove("on");
  }

  canvas.addEventListener("pointerdown", function (event) {
    isDrawing = true;
    lastPoint = getPoint(event);
    canvas.setPointerCapture(event.pointerId);
    drawLine(lastPoint, lastPoint);
  });

  canvas.addEventListener("pointermove", function (event) {
    if (!isDrawing) return;
    const nextPoint = getPoint(event);
    drawLine(lastPoint, nextPoint);
    lastPoint = nextPoint;
  });

  canvas.addEventListener("pointerup", function () {
    isDrawing = false;
    lastPoint = null;
  });
  canvas.addEventListener("pointercancel", function () {
    isDrawing = false;
    lastPoint = null;
  });

  for (let i = 0; i < swatches.length; i++) {
    swatches[i].addEventListener("click", function () {
      colourPicker.value = swatches[i].dataset.colour;
      for (let j = 0; j < swatches.length; j++) swatches[j].classList.toggle("on", swatches[j] === swatches[i]);
      usePen();
    });
  }

  colourPicker.addEventListener("input", function () {
    usePen();
    for (let i = 0; i < swatches.length; i++) swatches[i].classList.remove("on");
  });

  eraserButton.addEventListener("click", function () {
    currentTool = currentTool === "eraser" ? "pen" : "eraser";
    eraserButton.classList.toggle("on", currentTool === "eraser");
  });

  clearButton.addEventListener("click", makeBoardWhite);

  shareButton.addEventListener("click", function () {
    canvas.toBlob(function (blob) {
      if (!blob) return;
      const pictureFile = new File([blob], "whiteboard.png", { type: "image/png" });
      whenShared(pictureFile);
    }, "image/png");
  });
}

// The whiteboard sends one finished picture through the same file upload used by other files.
