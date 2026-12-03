
        export default function ({ parentElement, data, setTriggerValue }) {
            const grid = parentElement.querySelector(".pacs-images");
            const stage = grid.querySelector(".pacs-stage");
            const before = stage.querySelector("canvas");
            const after = grid.querySelector(".pacs-after");
            const draft = stage.querySelector(".pacs-draft");
            const { width, height } = data;
            const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

            grid.dataset.compare = String(Boolean(data.after));
            stage.dataset.draw = String(data.draw);
            after.hidden = !data.after;
            draft.hidden = true;

            let view = { zoom: data.zoom, x: data.x, y: data.y };
            let target = { ...view };
            let frame = 0;
            let timer = 0;
            let disposed = false;
            let start = null;
            let pointer = null;

            function crop(current, round = false) {
                const dimension = (size) => {
                    const value = size / current.zoom;
                    return Math.max(1, round ? Math.round(value) : value);
                };
                const w = dimension(width);
                const h = dimension(height);
                return {
                    w, h,
                    x: clamp(current.x, 0, width - w),
                    y: clamp(current.y, 0, height - h),
                };
            }

            // 배율만 바뀌어 다시 그릴 때는 이미 불러온 이미지를 재사용한다.
            const loaded = grid.pacsSources || (grid.pacsSources = {});
            function sourceFor(slot, png) {
                if (loaded[slot]?.png !== png) {
                    const image = new Image();
                    image.src = "data:image/png;base64," + png;
                    loaded[slot] = { png, image };
                }
                return loaded[slot].image;
            }

            const sources = [[before, sourceFor("before", data.before)]];
            if (data.after) sources.push([after, sourceFor("after", data.after)]);

            function draw(exact = false) {
                const area = crop(view, exact);
                for (const [canvas, source] of sources) {
                    if (!source.complete || !source.naturalWidth) continue;
                    canvas.getContext("2d").drawImage(
                        source, area.x, area.y, area.w, area.h, 0, 0, width, height
                    );
                }
            }

            for (const [canvas, source] of sources) {
                if (canvas.width !== width) canvas.width = width;
                if (canvas.height !== height) canvas.height = height;
                source.onload = () => { if (!disposed) draw(!frame); };
            }
            draw(true);

            function point(event, canvas) {
                const bounds = canvas.getBoundingClientRect();
                if (!bounds.width || !bounds.height) return null;
                return {
                    x: clamp((event.clientX - bounds.left) / bounds.width, 0, 1),
                    y: clamp((event.clientY - bounds.top) / bounds.height, 0, 1),
                };
            }

            function animate() {
                const close =
                    Math.abs(target.zoom - view.zoom) < .001
                    && Math.abs(target.x - view.x) < .15
                    && Math.abs(target.y - view.y) < .15;

                if (close) {
                    view = { ...target };
                    frame = 0;
                    draw(true);
                    return;
                }

                view = {
                    zoom: view.zoom + (target.zoom - view.zoom) * .28,
                    x: view.x + (target.x - view.x) * .28,
                    y: view.y + (target.y - view.y) * .28,
                };
                draw();
                frame = requestAnimationFrame(animate);
            }

            function onWheel(event) {
                if (event.ctrlKey || event.metaKey || !event.deltaY) return;
                const anchor = point(event, event.currentTarget);
                if (!anchor || !sources[0][1].naturalWidth) return;
                event.preventDefault();
                if (start) return;

                const direction = event.deltaY < 0 ? 1 : -1;
                const nextZoom = clamp(
                    Math.round((target.zoom + direction * data.step) * 1000) / 1000,
                    1, 4
                );
                if (nextZoom === target.zoom) return;

                const oldArea = crop(target, true);
                const nextArea = crop({ zoom: nextZoom, x: 0, y: 0 }, true);
                target = {
                    zoom: nextZoom,
                    x: clamp(oldArea.x + anchor.x * (oldArea.w - nextArea.w), 0, width - nextArea.w),
                    y: clamp(oldArea.y + anchor.y * (oldArea.h - nextArea.h), 0, height - nextArea.h),
                };

                if (!frame) frame = requestAnimationFrame(animate);
                clearTimeout(timer);
                timer = setTimeout(() => {
                    timer = 0;
                    if (frame) cancelAnimationFrame(frame);
                    frame = 0;
                    target.x = Math.round(target.x);
                    target.y = Math.round(target.y);
                    view = { ...target };
                    draw(true);
                    setTriggerValue("action", { kind: "view", ...target });
                }, data.settleMs);
            }

            function clearDrag() {
                start = null;
                pointer = null;
                draft.hidden = true;
            }

            stage.onpointerdown = (event) => {
                if (!data.draw || timer || start || event.button !== 0) return;
                if (!sources[0][1].naturalWidth) return;
                const position = point(event, before);
                if (!position) return;
                event.preventDefault();
                start = position;
                pointer = event.pointerId;
                stage.setPointerCapture(pointer);
            };

            stage.onpointermove = (event) => {
                if (!start || event.pointerId !== pointer) return;
                const end = point(event, before);
                if (!end) return;

                draft.style.left = `${100 * Math.min(start.x, end.x)}%`;
                draft.style.top = `${100 * Math.min(start.y, end.y)}%`;
                draft.style.width = `${100 * Math.abs(start.x - end.x)}%`;
                draft.style.height = `${100 * Math.abs(start.y - end.y)}%`;
                draft.hidden = false;
            };

            stage.onpointerup = (event) => {
                if (!start || event.pointerId !== pointer) return;
                const end = point(event, before);
                const bounds = before.getBoundingClientRect();

                if (
                    end
                    && Math.abs(end.x - start.x) * bounds.width >= 3
                    && Math.abs(end.y - start.y) * bounds.height >= 3
                ) {
                    const area = crop(view, true);
                    const x = Math.floor(area.x + Math.min(start.x, end.x) * area.w);
                    const y = Math.floor(area.y + Math.min(start.y, end.y) * area.h);
                    const right = Math.min(
                        width, Math.ceil(area.x + Math.max(start.x, end.x) * area.w)
                    );
                    const bottom = Math.min(
                        height, Math.ceil(area.y + Math.max(start.y, end.y) * area.h)
                    );
                    setTriggerValue("action", {
                        kind: "roi", x, y, width: right - x, height: bottom - y,
                    });
                }
                clearDrag();
            };

            stage.onpointercancel = clearDrag;
            stage.onlostpointercapture = clearDrag;
            before.addEventListener("wheel", onWheel, { passive: false });
            after.addEventListener("wheel", onWheel, { passive: false });

            return () => {
                disposed = true;
                clearTimeout(timer);
                if (frame) cancelAnimationFrame(frame);
                clearDrag();
                before.removeEventListener("wheel", onWheel);
                after.removeEventListener("wheel", onWheel);
                for (const [, source] of sources) source.onload = null;
                stage.onpointerdown = null;
                stage.onpointermove = null;
                stage.onpointerup = null;
                stage.onpointercancel = null;
                stage.onlostpointercapture = null;
            };
        }
    