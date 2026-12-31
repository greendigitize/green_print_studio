frappe.pages["green-print-studio"].on_page_load = function (wrapper) {
	// v15 keeps its workspace list on the left, exactly like Expenses or Stock. v16 has its own sidebar.
	const v15 = parseInt((frappe.boot.versions || {}).frappe) < 16;
	const page = frappe.ui.make_app_page({ parent: wrapper, title: v15 ? __("Print Studio") : __("Green Print Studio"), single_column: !v15 });
	if (v15) wrapper.workspace_list = new GreenWorkspaceList(wrapper);
	wrapper.studio = new GreenPrintStudio(wrapper, page);
};

frappe.pages["green-print-studio"].on_page_show = function (wrapper) {
	if (wrapper.workspace_list) {
		wrapper.workspace_list.show();
		// a workspace shows no breadcrumb; the desk adds one to every other page
		delete frappe.breadcrumbs.all[frappe.breadcrumbs.current_page()];
		frappe.breadcrumbs.update();
	}
	wrapper.studio && wrapper.studio.show();
};

// The left list of v15. The desk draws it only on its own workspace page, so it is drawn here the same way.
class GreenWorkspaceList {
	constructor(wrapper) {
		this.side = $('<div class="list-sidebar overlay-sidebar hidden-xs hidden-sm"><div class="desk-sidebar list-unstyled sidebar-menu"></div></div>')
			.appendTo($(wrapper).find(".layout-side-section").addClass("gpst-side"))
			.find(".desk-sidebar");
		this.side.on("click", ".standard-sidebar-label", (e) => {
			const label = $(e.currentTarget);
			const closed = label.attr("aria-expanded") === "true";
			label.attr("aria-expanded", String(!closed)).find("use").attr("href", closed ? "#es-line-right-chevron" : "#es-line-down");
			label.siblings(".sidebar-item-container").toggleClass("hidden", closed);
		});
		this.side.on("click", ".drop-icon", (e) => {
			const button = $(e.currentTarget);
			const child = button.closest(".sidebar-item-container").children(".sidebar-child-item").toggleClass("hidden");
			button.find("use").attr("href", child.hasClass("hidden") ? "#es-line-down" : "#es-line-up");
		});
	}

	show() {
		frappe.call({ method: "frappe.desk.desktop.get_workspace_sidebar_items" }).then((r) => {
			const pages = ((r && r.message && r.message.pages) || []).filter((p) => !p.is_hidden);
			const text = JSON.stringify(pages.map((p) => [p.name, p.title, p.icon, p.parent_page, p.public]));
			if (text === this.text) return;
			this.text = text;
			this.side.html(
				this.section(__("Personal", null, "Workspace Category"), pages.filter((p) => !p.public)) +
					this.section(__("Public", null, "Workspace Category"), pages.filter((p) => p.public))
			);
		});
	}

	section(label, pages) {
		const top = pages.filter((p) => !p.parent_page);
		if (!top.length) return "";
		return `<div class="standard-sidebar-section nested-container"><button class="btn-reset standard-sidebar-label" aria-expanded="true"><span>${frappe.utils.icon("es-line-down", "xs")}</span><span class="section-title">${label}</span></button>${top.map((p) => this.item(p, pages)).join("")}</div>`;
	}

	item(p, pages) {
		const esc = frappe.utils.escape_html;
		const children = pages.filter((c) => c.parent_page === p.title && c.name !== p.name);
		const slug = frappe.router.slug(p.title);
		const icon = p.public ? frappe.utils.icon(p.icon || "folder-normal", "md") : `<span class="indicator ${esc(p.indicator_color || "green")}"></span>`;
		return `<div class="sidebar-item-container"><div class="desk-sidebar-item standard-sidebar-item ${p.public && slug === "print-studio" ? "selected" : ""}">
			<a href="/app/${p.public ? "" : "private/"}${esc(slug)}" class="item-anchor" title="${esc(__(p.title))}"><span class="sidebar-item-icon">${icon}</span><span class="sidebar-item-label">${esc(__(p.title))}</span></a>
			<div class="sidebar-item-control">${children.length ? `<button class="btn-reset drop-icon" aria-label="${__("Open")}">${frappe.utils.icon("es-line-down", "sm")}</button>` : ""}</div></div>
			<div class="sidebar-child-item nested-container hidden">${children.map((c) => this.item(c, pages)).join("")}</div></div>`;
	}
}

class GreenPrintStudio {
	constructor(wrapper, page) {
		this.page = page;
		this.undo = [];
		this.redo = [];
		this.sel = null;
		this.request = 0;
		this.colors = ["#0b6b52", "#1d4e89", "#8a1c33", "#b4541a", "#4b3b8f", "#23303a"];
		this.root = $(`<div class="gpst ${parseInt((frappe.boot.versions || {}).frappe) >= 16 ? "wide" : ""}"></div>`).appendTo(page.main);
		this.ready = this.call("boot").then((boot) => {
			if (!boot) return;
			this.boot = boot;
			if (!document.getElementById("gpst-fonts")) {
				$('<style id="gpst-fonts"></style>').text(boot.font_css).appendTo(document.head);
			}
			this.make();
		});
		window.addEventListener("beforeunload", (e) => {
			if (this.dirty && frappe.get_route()[0] === "green-print-studio") e.preventDefault();
		});
	}

	// ---- helpers ---------------------------------------------------------------------------
	call(method, args, freeze) {
		// frappe.call shows the error itself; here a failed call simply gives nothing
		return new Promise((done) => {
			frappe.call({ method: `green_print_studio.studio.${method}`, args: args || {}, freeze: !!freeze }).then(
				(r) => done(r && r.message),
				() => done(undefined)
			);
		});
	}

	esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	$(selector) {
		return this.root.find(selector);
	}

	block() {
		return this.layout && this.layout.blocks.find((b) => b.id === this.sel);
	}

	remember() {
		this.undo.push(JSON.stringify(this.layout));
		if (this.undo.length > 80) this.undo.shift();
		this.redo = [];
		this.set_dirty(true);
	}

	set_dirty(value) {
		this.dirty = value;
		const status = this.info ? this.info.status : "";
		const text = value ? __("Not saved") : __(status || "Draft");
		this.page.set_indicator(text, value ? "orange" : status === "Published" ? "green" : "blue");
	}

	change(fn, options) {
		this.remember();
		fn(this.layout);
		this.refresh(options);
	}

	// ---- frame -----------------------------------------------------------------------------
	make() {
		const opt = (list) => list.map(([v, l]) => `<option value="${this.esc(v)}">${this.esc(l)}</option>`).join("");
		this.root.html(`
			<div class="gpst-bar">
				<label>${__("Document")}<select data-k="doctype">${opt(this.boot.doctypes.map((d) => [d, __(d)]))}</select></label>
				<label>${__("Layout")}<select data-k="name"></select></label>
				<label>${__("Language")}<select data-k="lang">${opt([["", "English"], ["ar", "English + Arabic"], ["ur", "English + Urdu"]])}</select></label>
				<label>${__("Paper")}<select data-k="paper">${opt([["A4", "A4"], ["80mm", __("80mm thermal")]])}</select></label>
				<div><label>${__("Preview with")}</label><div class="gpst-voucher"></div></div>
				<button class="btn btn-default btn-sm" data-a="undo">${__("Undo")}</button>
				<button class="btn btn-default btn-sm" data-a="redo">${__("Redo")}</button>
				<div class="gpst-tabs"><button data-tab="design" class="on">${__("Design")}</button><button data-tab="codes">${__("Code List")}</button></div>
			</div>
			<div data-view="design">
				<div class="gpst-samples"><span>${__("Samples")}</span>${Object.entries(this.boot.designs)
					.map(([k, l]) => `<button data-design="${k}">${this.esc(__(l))}</button>`)
					.join("")}</div>
				<div class="gpst-work">
					<div class="gpst-pane gpst-pal"><h5>${__("Blocks")}</h5>${Object.entries(this.boot.blocks)
						.map(([k, l]) => `<button data-t="${k}">${this.esc(__(l))}</button>`)
						.join("")}<p>${__("Drag a block onto the paper, or click it to add it.")}</p></div>
					<div class="gpst-desk"><div class="gpst-fit"><div class="gpst-paper"></div></div></div>
					<div class="gpst-pane gpst-ins"></div>
				</div>
			</div>
			<div data-view="codes" style="display:none"><div class="gpst-codes"></div></div>
			<div class="gpst-foot"><span>greendigitize@gmail.com by HAFIZ SAQIB</span><span>Made with 💝 from Pakistan</span></div>`);
		this.ghost = $('<div class="gpst-ghost"></div>').appendTo(document.body);
		this.paper = this.$(".gpst-paper")[0];
		this.shadow = this.paper.attachShadow({ mode: "open" });

		this.voucher = frappe.ui.form.make_control({
			parent: this.$(".gpst-voucher"),
			df: {
				fieldtype: "Link",
				fieldname: "voucher",
				options: this.boot.doctypes[0],
				placeholder: __("Newest voucher"),
				change: () => {
					const value = this.voucher.get_value();
					if ((value || null) !== (this.docname || null)) {
						this.docname = value || null;
						this.preview();
					}
				},
			},
			render_input: true,
		});

		this.page.set_primary_action(__("Publish"), () => this.publish());
		this.page.set_secondary_action(__("Save Draft"), () => this.save());
		const menu = [
			[__("Test PDF"), () => this.test_pdf()],
			[__("Use as Default Print"), () => this.set_default()],
			[__("New Layout"), () => this.create()],
			[__("Copy this Layout"), () => this.create(true)],
			[__("Page Margins"), () => this.margins()],
			[__("Older Versions"), () => this.versions()],
			[__("Reset to Sample"), () => this.apply_sample(this.layout.design)],
			[__("Delete Layout"), () => this.remove()],
		];
		menu.forEach(([label, fn]) => this.page.add_menu_item(label, fn));
		this.bind();
		this.observer = new ResizeObserver(() => this.fit());
		this.observer.observe(this.$(".gpst-desk")[0]);
	}

	bind() {
		const root = this.root;
		root.on("change", "[data-k]", (e) => {
			const key = e.target.dataset.k;
			const value = e.target.value;
			if (key === "doctype") this.leave(() => this.open(value), () => (e.target.value = this.doctype));
			else if (key === "name") this.leave(() => this.load(value), () => (e.target.value = this.name));
			else this.change((l) => (l[key] = value));
		});
		root.on("click", "[data-tab]", (e) => this.tab(e.currentTarget.dataset.tab));
		root.on("click", "[data-a=undo]", () => this.step(this.undo, this.redo));
		root.on("click", "[data-a=redo]", () => this.step(this.redo, this.undo));
		root.on("click", "[data-design]", (e) => this.apply_sample(e.currentTarget.dataset.design));
		root.on("click", "[data-t]", (e) => {
			if (this.swallow) return;
			this.insert(e.currentTarget.dataset.t);
		});
		this.bind_inspector();
		this.bind_drag();
		this.bind_codes();
		$(document).on("keydown.gpst", (e) => {
			if (frappe.get_route()[0] !== "green-print-studio" || $(e.target).is("input,textarea,select")) return;
			if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
				e.preventDefault();
				e.shiftKey ? this.step(this.redo, this.undo) : this.step(this.undo, this.redo);
			} else if (e.key === "Delete" && this.block()) {
				this.change((l) => (l.blocks = l.blocks.filter((b) => b.id !== this.sel)));
			}
		});
	}

	leave(go, stay) {
		if (!this.dirty) return go();
		frappe.confirm(__("Your changes are not saved. Continue without saving?"), go, stay);
	}

	step(from, to) {
		if (!from.length) return;
		to.push(JSON.stringify(this.layout));
		this.layout = JSON.parse(from.pop());
		this.set_dirty(true);
		this.refresh();
	}

	// ---- opening ---------------------------------------------------------------------------
	show() {
		this.ready.then(() => {
			if (!this.boot) return;
			const want = frappe.route_options || {};
			frappe.route_options = null;
			if (want.doctype && this.boot.doctypes.includes(want.doctype)) {
				const go = () => {
					this.docname = want.docname || null;
					this.open(want.doctype, want.layout);
				};
				this.leave(go, () => {});
			} else if (want.doctype) {
				frappe.msgprint(__("{0} is not available in Green Print Studio yet.", [__(want.doctype)]));
				if (!this.layout) this.open(this.default_doctype());
			} else if (!this.layout) {
				this.open(this.default_doctype());
			} else {
				this.fit();
			}
		});
	}

	default_doctype() {
		return this.boot.doctypes.includes("Sales Invoice") ? "Sales Invoice" : this.boot.doctypes[0];
	}

	open(doctype, name) {
		if (doctype !== this.doctype && !(frappe.route_options || {}).docname && this.doctype) this.docname = name ? this.docname : null;
		this.doctype = doctype;
		return Promise.all([this.call("get_layouts", { doctype }), this.call("get_fields", { doctype })]).then(([rows, fields]) => {
			if (!rows || !fields) return;
			this.rows = rows;
			this.fields = fields;
			this.$("[data-k=doctype]").val(doctype);
			this.voucher.df.options = doctype;
			this.voucher.set_value(this.docname || "");
			const found = rows.find((r) => r.name === name || r.print_format === name) || rows.find((r) => r.is_default) || rows[0];
			if (found) return this.load(found.name);
			this.call("get_sample", { doctype }).then((layout) => this.use({ name: null, status: "Draft", layout, history: [] }));
		});
	}

	list_layouts() {
		const label = (r) => r.name + (r.company ? ` · ${r.company}` : "") + (r.is_default ? ` ★` : "");
		this.$("[data-k=name]")
			.html(
				(this.name ? "" : `<option value="">${__("New layout")}</option>`) +
					this.rows.map((r) => `<option value="${this.esc(r.name)}">${this.esc(label(r))}</option>`).join("")
			)
			.val(this.name || "");
	}

	load(name) {
		return this.call("get_layout", { name }).then((info) => info && this.use(info));
	}

	use(info) {
		this.info = info;
		this.name = info.name;
		this.layout = info.layout;
		this.undo = [];
		this.redo = [];
		this.sel = null;
		this.list_layouts();
		this.set_dirty(false);
		this.refresh();
	}

	reload_rows() {
		return this.call("get_layouts", { doctype: this.doctype }).then((rows) => {
			this.rows = rows;
			this.list_layouts();
		});
	}

	// ---- drawing ---------------------------------------------------------------------------
	refresh(options) {
		const o = options || {};
		this.$("[data-k=lang]").val(this.layout.lang);
		this.$("[data-k=paper]").val(this.layout.paper);
		this.$("[data-a=undo]").prop("disabled", !this.undo.length);
		this.$("[data-a=redo]").prop("disabled", !this.redo.length);
		this.$("[data-design]").each((_, b) => void b.classList.toggle("on", b.dataset.design === this.layout.design));
		if (!o.keep_inspector) this.inspector();
		if (o.wait) {
			clearTimeout(this.timer);
			this.timer = setTimeout(() => this.preview(), o.wait);
		} else {
			this.preview();
		}
	}

	preview() {
		if (!this.layout) return;
		if (this.view === "codes") this.codes();
		const ticket = ++this.request;
		$(this.paper).addClass("busy");
		this.call("preview", { doctype: this.doctype, layout: JSON.stringify(this.layout), docname: this.docname })
			.then((r) => {
				if (ticket !== this.request || !r) return;
				this.missing = r.missing;
				const thermal = this.layout.paper === "80mm";
				const m = this.layout.margins;
				this.shadow.innerHTML = `<style>:host{all:initial}${r.css}
					.sheet{width:${thermal ? "80mm" : "210mm"};min-height:${thermal ? "60mm" : "297mm"};padding:${m.top}mm ${m.right}mm ${m.bottom}mm ${m.left}mm;box-sizing:border-box}
					[data-i]{position:relative;cursor:grab;min-height:14px}
					[data-i]:hover{outline:1.5px dashed #e4553d;outline-offset:2px}
					[data-i].sel{outline:2px solid #e4553d;outline-offset:2px}
					.grip{position:absolute;right:-6px;top:-13px;background:#e4553d;color:#fff;font:700 11px/22px sans-serif;padding:0 9px;border-radius:6px;cursor:grab;touch-action:none;z-index:3}
					.before::before,.after::after{content:"";position:absolute;left:0;right:0;height:4px;background:#e4553d;border-radius:3px;z-index:4;top:-6px}
					.after::after{top:auto;bottom:-6px}
					.blank{font:14px sans-serif;color:#667;text-align:center;padding:60px 20px}
					</style><div class="sheet">${this.layout.blocks.length ? r.html : `<div class="blank">${__("Empty paper. Drag a block here.")}</div>`}</div>`;
				this.mark();
				this.fit();
				this.shadow.querySelectorAll("img").forEach((img) => (img.onload = () => this.fit()));
			})
			.finally(() => ticket === this.request && $(this.paper).removeClass("busy"));
	}

	mark() {
		this.shadow.querySelectorAll("[data-i]").forEach((el) => {
			const on = +el.dataset.i === this.sel;
			el.classList.toggle("sel", on);
			const grip = el.querySelector(":scope > .grip");
			if (on && !grip) $(`<span class="grip">${__("Drag")}</span>`).prependTo(el);
			if (!on && grip) grip.remove();
		});
	}

	select(id) {
		if (id !== this.sel) this.caret = null;
		this.sel = id;
		this.mark();
		this.inspector();
	}

	fit() {
		const desk = this.$(".gpst-desk")[0];
		const width = desk.clientWidth - 2 * parseFloat(getComputedStyle(desk).paddingLeft);
		const w = this.paper.offsetWidth;
		if (!w || width <= 0) return;
		const z = Math.min(1.15, width / w, this.layout && this.layout.paper === "80mm" ? 1.15 : 9);
		this.paper.style.transform = `scale(${z})`;
		this.$(".gpst-fit").css({ width: w * z, height: this.paper.offsetHeight * z });
	}

	// ---- blocks ----------------------------------------------------------------------------
	new_block(t) {
		const wide = ["items", "sign", "line", "gap", "text", "terms"].includes(t);
		const id = Math.max(0, ...this.layout.blocks.map((b) => b.id)) + 1;
		const block = { id, t, w: wide ? "full" : "half", al: "", sz: "" };
		if (t === "text") block.x = __("Write here. Example: Dear {0}", ["{{ party_name }}"]);
		if (this.boot.flags[t]) block.show = Object.assign({}, this.boot.flags[t]);
		if (t === "sign") block.names = ["issued_by", "checked_by", "received_by"];
		if (t === "items") block.cols = this.default_cols();
		if (t === "logo") block.h = 60;
		if (t === "meta") block.fields = [];
		return block;
	}

	default_cols() {
		const main = this.layout.blocks.find((b) => b.t === "items");
		if (main) return JSON.parse(JSON.stringify(main.cols));
		return this.fields.columns.some((c) => c.f === "debit" && !this.fields.columns.some((x) => x.f === "qty"))
			? [{ f: "account" }, { f: "description" }, { f: "debit" }, { f: "credit" }]
			: [{ f: "_idx" }, { f: "_item" }, { f: "qty" }, { f: "uom" }];
	}

	insert(t) {
		const block = this.new_block(t);
		const at = this.layout.blocks.findIndex((b) => b.id === this.sel);
		this.sel = block.id;
		this.caret = null;
		this.change((l) => l.blocks.splice(at < 0 ? l.blocks.length : at + 1, 0, block));
	}

	apply_sample(design) {
		const args = { doctype: this.doctype, design, paper: this.layout.paper, color: this.layout.color, lang: this.layout.lang };
		this.call("get_sample", args).then((layout) => {
			if (!layout) return;
			this.remember();
			this.sel = null;
			this.layout = layout;
			this.refresh();
			frappe.show_alert({ message: __("Sample opened. Undo brings your layout back."), indicator: "blue" });
		});
	}

	// ---- drag and drop ---------------------------------------------------------------------
	bind_drag() {
		const block_of = (e) => e.composedPath().find((n) => n.dataset && n.dataset.i);
		this.$(".gpst-pal").on("pointerdown", "[data-t]", (e) => {
			const o = e.originalEvent;
			if (o.pointerType === "mouse" && !o.button) this.drag = { t: e.currentTarget.dataset.t, x: o.clientX, y: o.clientY, pid: o.pointerId };
		});
		this.shadow.addEventListener("pointerdown", (e) => {
			const el = block_of(e);
			const grip = e.composedPath().some((n) => n.classList && n.classList.contains("grip"));
			if (!el || !(e.pointerType === "mouse" ? !e.button : grip)) return;
			e.preventDefault();
			this.drag = { id: +el.dataset.i, x: e.clientX, y: e.clientY, pid: e.pointerId };
		});
		this.shadow.addEventListener("click", (e) => {
			if (this.swallow) return;
			const el = block_of(e);
			this.select(el ? +el.dataset.i : null);
		});
		window.addEventListener("pointermove", (e) => this.drag_move(e));
		window.addEventListener("pointerup", (e) => this.drag_end(e));
		window.addEventListener("pointercancel", (e) => this.drag_end(e));
	}

	drag_move(e) {
		const d = this.drag;
		if (!d || e.pointerId !== d.pid) return;
		if (!d.on) {
			if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 6) return;
			d.on = true;
			const kind = d.t || this.layout.blocks.find((b) => b.id === d.id).t;
			this.ghost.text(__(this.boot.blocks[kind])).show();
		}
		this.ghost.css({ left: e.clientX + 12, top: e.clientY + 8 });
		this.clear_drop();
		const spot = this.spot(e.clientX, e.clientY);
		if (spot && spot.el) spot.el.classList.add(spot.after ? "after" : "before");
	}

	clear_drop() {
		this.shadow.querySelectorAll(".before,.after").forEach((el) => el.classList.remove("before", "after"));
	}

	spot(x, y) {
		const paper = this.paper.getBoundingClientRect();
		if (x < paper.left - 20 || x > paper.right + 20 || y < paper.top - 20 || y > paper.bottom + 20) return null;
		let best = null;
		let distance = Infinity;
		this.shadow.querySelectorAll("[data-i]").forEach((el) => {
			if (+el.dataset.i === this.drag.id) return;
			const r = el.getBoundingClientRect();
			const d = Math.max(r.top - y, 0, y - r.bottom) * 3 + Math.max(r.left - x, 0, x - r.right);
			if (d < distance) {
				distance = d;
				best = { el, id: +el.dataset.i, after: y > r.top + r.height / 2 };
			}
		});
		return best || { id: null };
	}

	drag_end(e) {
		const d = this.drag;
		if (!d || e.pointerId !== d.pid) return;
		if (d.on) {
			const spot = e.type === "pointerup" ? this.spot(e.clientX, e.clientY) : null;
			this.swallow = true;
			setTimeout(() => (this.swallow = false), 50);
			if (spot) {
				const added = d.t ? this.new_block(d.t) : null;
				this.change((l) => {
					const block = added || l.blocks.splice(l.blocks.findIndex((b) => b.id === d.id), 1)[0];
					const at = l.blocks.findIndex((b) => b.id === spot.id);
					l.blocks.splice(at < 0 ? l.blocks.length : at + (spot.after ? 1 : 0), 0, block);
					this.sel = block.id;
				});
			}
		}
		this.drag = null;
		this.ghost.hide();
		this.clear_drop();
	}

	// ---- inspector -------------------------------------------------------------------------
	inspector() {
		const b = this.block();
		const seg = (key, now, list) =>
			`<div class="gpst-seg">${list.map(([v, l]) => `<button data-p="${key}" data-v="${v}" class="${(now || "") === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
		let html = "";
		if (!b) {
			html = `<h5>${__("Settings")}</h5><p>${__("Click a block on the paper to change it.")}</p>`;
		} else {
			html = `<h5>${this.esc(__(this.boot.blocks[b.t]))}</h5>`;
			if (["title", "text", "terms"].includes(b.t)) {
				html += `<label>${__("Text")}</label><textarea data-i="x" rows="${b.t === "title" ? 2 : 5}" placeholder="${b.t === "title" ? __("Automatic title") : b.t === "terms" ? __("Terms of the voucher") : ""}">${this.esc(b.x)}</textarea>
					<button data-a="insert_code">${__("Insert a Code")}</button>`;
			}
			if (["field", "qr", "bar"].includes(b.t)) {
				const f = this.fields.fields.find((x) => x.f === b.f);
				const none = b.t === "field" ? __("Choose a field") : b.t === "qr" ? __("Automatic (ZATCA / FBR)") : __("Voucher number");
				html += `<label>${__("Field")}</label><button data-a="field">${this.esc(f ? f.l : b.f || none)}</button>`;
				if (b.f && b.t !== "field") html += `<button data-a="field_auto">${__("Back to automatic")}</button>`;
			}
			if (["field", "party", "words", "bank", "terms"].includes(b.t)) {
				html += `<label>${__("Own heading (optional)")}</label><input type="text" data-i="lbl" value="${this.esc(b.lbl)}">`;
			}
			if (b.t === "logo") {
				html += `<button data-a="image">${__("Upload Image")}</button>${b.url ? `<button data-a="image_clear">${__("Use Company Logo")}</button>` : ""}
					<label>${__("Height")}</label><input type="range" min="20" max="200" data-i="h" value="${b.h}">`;
			}
			if (b.t === "items") {
				html += `<label>${__("Columns")}</label>${this.col_list(b.cols, "cols")}<button data-a="add_col">${__("Add Column")}</button>`;
			}
			if (b.t === "meta") {
				html += b.own
					? `<label>${__("Lines")}</label>${this.col_list(b.fields, "fields")}<button data-a="add_meta">${__("Add Line")}</button><button data-a="meta_auto">${__("Back to automatic")}</button>`
					: `<button data-a="meta_own">${__("Choose the Lines")}</button>`;
			}
			if (b.t === "sign") {
				html += `<label>${__("Names, one per line")}</label><textarea data-i="names" rows="4">${this.esc(b.names.map((n) => this.boot.signers[n] || n).join("\n"))}</textarea>`;
			}
			const priced = this.fields.columns.some((c) => c.f === "item_code");
			const skip = b.t !== "items" ? [] : priced ? ["refs"] : this.doctype === "Payment Entry" ? ["desc", "code", "image"] : ["desc", "code", "image", "refs"];
			html += Object.keys(b.show || {})
				.filter((k) => !skip.includes(k))
				.map((k) => `<label class="ck"><input type="checkbox" data-flag="${k}" ${b.show[k] ? "checked" : ""}>${this.esc(this.flag_label(b.t, k))}</label>`)
				.join("");
			html += `<label>${__("Width")}</label>${seg("w", b.w, [["full", __("Full")], ["half", __("Half")]])}
				<label>${__("Position")}</label>${seg("al", b.al, [["", __("Left")], ["center", __("Center")], ["right", __("Right")]])}
				<label>${__("Size")}</label>${seg("sz", b.sz, [["s", __("Small")], ["", __("Normal")], ["l", __("Large")]])}
				<label class="ck"><input type="checkbox" data-bold ${b.bd ? "checked" : ""}>${__("Bold")}</label>
				<div class="gpst-seg"><button data-m="-1">${__("Up")}</button><button data-m="1">${__("Down")}</button></div>
				<div class="gpst-seg"><button data-m="copy">${__("Copy")}</button><button data-m="del" class="del">${__("Remove")}</button></div>`;
		}
		html += `<h5 style="margin-top:14px">${__("Color")}</h5><div class="gpst-colors">${this.colors
			.map((c) => `<button data-c="${c}" style="background:${c}" class="${this.layout.color === c ? "on" : ""}" aria-label="${c}"></button>`)
			.join("")}<input type="color" data-pick value="${this.layout.color}" aria-label="${__("Own color")}"></div>`;
		this.$(".gpst-ins").html(html);
	}

	flag_label(t, k) {
		const names = {
			address: __("Address"), vat: __("VAT / Tax No"), cr: __("CR No"), phone: __("Phone"), email: __("Email"), website: __("Website"),
			arabic: t === "co" ? __("Arabic name") : __("Arabic"), contact: __("Contact person"), shipping: __("Shipping address"), desc: __("Item description"),
			code: __("Item code"), image: __("Item image"), refs: __("Paid invoices table"), paid: __("Paid and balance"), breakup: __("Tax lines"),
			english: __("English words"), second: __("Arabic words"), user: __("Name of the user who made it"),
		};
		return names[k] || k;
	}

	col_label(c) {
		const ready = { _idx: "#", _item: __("Item"), _vat: __("VAT / Tax amount"), _vat_rate: __("VAT / Tax %"), _total: __("Total with tax"), _text: __("Text") };
		const f = [...this.fields.columns, ...this.fields.fields].find((x) => x.f === c.f);
		return c.l || ready[c.f] || (f ? f.l : c.f);
	}

	col_list(cols, key) {
		return `<div class="gpst-list">${cols
			.map(
				(c, i) =>
					`<div><span data-edit="${i}" data-list="${key}" title="${__("Click to change heading and width")}">${this.esc(this.col_label(c))}</span><button data-move="${i}" data-by="-1" data-list="${key}" aria-label="${__("Up")}">↑</button><button data-move="${i}" data-by="1" data-list="${key}" aria-label="${__("Down")}">↓</button><button data-drop="${i}" data-list="${key}" aria-label="${__("Remove")}">×</button></div>`
			)
			.join("")}</div>`;
	}

	bind_inspector() {
		const pane = this.$(".gpst-ins");
		const act = {
			insert_code: () => this.pick_code((code) => this.type_code(code)),
			field: () => this.pick(__("Choose a field"), this.fields.fields, (f) => this.edit((b) => (b.f = f.f))),
			field_auto: () => this.edit((b) => (b.f = "")),
			image: () =>
				new frappe.ui.FileUploader({
					allow_multiple: false,
					make_attachments_public: true,
					restrictions: { allowed_file_types: ["image/*"] },
					on_success: (file) => {
						if (!file.file_url.startsWith("/files/")) return frappe.msgprint(__("Please upload the image as a public file."));
						this.edit((b) => (b.url = file.file_url));
					},
				}),
			image_clear: () => this.edit((b) => (b.url = "")),
			add_col: () => {
				const ready = [["_item", __("Item")], ["_idx", "#"], ["_vat", __("VAT / Tax amount")], ["_vat_rate", __("VAT / Tax %")], ["_total", __("Total with tax")], ["_text", __("Text with codes")]];
				const items = this.fields.columns.some((c) => c.f === "item_code");
				const list = [...(items ? ready : [ready[5]]).map(([f, l]) => ({ f, l, type: __("Ready") })), ...this.fields.columns];
				this.pick(__("Add Column"), list, (c) => {
					this.edit((b) => b.cols.push(c.f === "_text" ? { f: "_text", l: __("Text"), x: "{{ item.item_code }}" } : { f: c.f }));
					if (c.f === "_text") this.edit_col("cols", this.block().cols.length - 1);
				});
			},
			add_meta: () => this.pick(__("Add Line"), this.fields.fields, (f) => this.edit((b) => b.fields.push({ f: f.f }))),
			meta_own: () =>
				this.edit((b) => {
					b.own = 1;
					if (!b.fields.length) {
						const has = (f) => this.fields.fields.some((x) => x.f === f);
						b.fields = ["name", "posting_date", "transaction_date", "due_date", "po_no", "bill_no"].filter(has).map((f) => ({ f }));
					}
				}),
			meta_auto: () => this.edit((b) => (b.own = 0)),
		};
		pane.on("click", "[data-a]", (e) => act[e.currentTarget.dataset.a]());
		pane.on("click", "[data-p]", (e) => this.edit((b) => (b[e.currentTarget.dataset.p] = e.currentTarget.dataset.v)));
		pane.on("click", "[data-c]", (e) => this.change((l) => (l.color = e.currentTarget.dataset.c)));
		pane.on("change", "[data-pick]", (e) => this.change((l) => (l.color = e.target.value)));
		pane.on("change", "[data-flag]", (e) => this.edit((b) => (b.show[e.target.dataset.flag] = e.target.checked ? 1 : 0)));
		pane.on("change", "[data-bold]", (e) => this.edit((b) => (b.bd = e.target.checked ? 1 : 0)));
		pane.on("focusin", "textarea,input[type=text],input[type=range]", () => (this.typing = false));
		pane.on("input", "[data-i]", (e) => {
			const key = e.target.dataset.i;
			if (!this.typing) this.remember();
			this.typing = true;
			const b = this.block();
			if (key === "names") {
				const known = Object.entries(this.boot.signers);
				b.names = e.target.value.split("\n").map((n) => n.trim()).filter(Boolean).slice(0, 4).map((n) => (known.find(([, l]) => l.toLowerCase() === n.toLowerCase()) || [n])[0]);
			} else {
				b[key] = key === "h" ? +e.target.value : e.target.value;
			}
			this.refresh({ keep_inspector: true, wait: 350 });
		});
		pane.on("focusout", "textarea[data-i=x]", (e) => (this.caret = e.target.selectionEnd));
		pane.on("click", "[data-move]", (e) => {
			const d = e.currentTarget.dataset;
			this.edit((b) => {
				const list = b[d.list];
				const to = +d.move + +d.by;
				if (to >= 0 && to < list.length) list.splice(to, 0, list.splice(+d.move, 1)[0]);
			});
		});
		pane.on("click", "[data-drop]", (e) => {
			const d = e.currentTarget.dataset;
			if (this.block()[d.list].length < 2) return frappe.show_alert(__("At least one is needed."));
			this.edit((b) => b[d.list].splice(+d.drop, 1));
		});
		pane.on("click", "[data-edit]", (e) => this.edit_col(e.currentTarget.dataset.list, +e.currentTarget.dataset.edit));
		pane.on("click", "[data-m]", (e) => {
			const what = e.currentTarget.dataset.m;
			this.change((l) => {
				const i = l.blocks.findIndex((b) => b.id === this.sel);
				if (what === "del") {
					l.blocks.splice(i, 1);
					this.sel = null;
				} else if (what === "copy") {
					const copy = JSON.parse(JSON.stringify(l.blocks[i]));
					copy.id = Math.max(...l.blocks.map((b) => b.id)) + 1;
					l.blocks.splice(i + 1, 0, copy);
					this.sel = copy.id;
				} else {
					const to = i + +what;
					if (to >= 0 && to < l.blocks.length) l.blocks.splice(to, 0, l.blocks.splice(i, 1)[0]);
				}
			});
		});
	}

	edit(fn) {
		if (this.block()) this.change(() => fn(this.block()));
	}

	edit_col(list, i) {
		const col = this.block()[list][i];
		const fields = [{ fieldtype: "Data", fieldname: "l", label: __("Heading"), default: col.l || "", description: __("Leave empty for the automatic heading in both languages") }];
		if (list === "cols") fields.push({ fieldtype: "Float", fieldname: "w", label: __("Width in %"), default: col.w || "", description: __("Leave empty for automatic") });
		if (col.f === "_text") fields.push({ fieldtype: "Small Text", fieldname: "x", label: __("Text with codes"), default: col.x || "", description: __("Example: {0}", ["{{ item.item_code }} / {{ item.batch_no }}"]) });
		const d = new frappe.ui.Dialog({
			title: this.col_label(col),
			fields,
			primary_action_label: __("Apply"),
			primary_action: (v) => {
				d.hide();
				this.edit((b) => {
					const c = b[list][i];
					c.l = v.l || "";
					if (list === "cols") c.w = v.w || 0;
					if (c.f === "_text") c.x = v.x || "";
				});
			},
		});
		d.show();
	}

	// ---- pickers ---------------------------------------------------------------------------
	pick(title, list, done) {
		const d = new frappe.ui.Dialog({ title, fields: [{ fieldtype: "HTML", fieldname: "box" }] });
		const box = d.fields_dict.box.$wrapper;
		box.html(`<input type="text" class="form-control" placeholder="${__("Search")}"><div class="gpst-pick"></div>`);
		const draw = (term) => {
			const t = (term || "").toLowerCase();
			const rows = list.filter((x) => !t || `${x.l} ${x.f}`.toLowerCase().includes(t)).slice(0, 300);
			box.find(".gpst-pick").html(rows.map((x) => `<button data-n="${list.indexOf(x)}"><span>${this.esc(x.l)}</span><small>${this.esc(x.f)}</small></button>`).join("") || `<p style="padding:12px;margin:0">${__("Nothing found")}</p>`);
		};
		draw("");
		box.on("input", "input", (e) => draw(e.target.value));
		box.on("click", "[data-n]", (e) => {
			d.hide();
			done(list[+e.currentTarget.dataset.n]);
		});
		d.show();
		setTimeout(() => box.find("input").focus(), 400);
	}

	pick_code(done) {
		this.call("get_codes", { doctype: this.doctype, layout: JSON.stringify(this.layout), docname: this.docname }).then((r) => {
			if (!r) return;
			const list = r.groups.filter((g) => !g.main).flatMap((g) => g.rows.map((x) => ({ l: `${x.label} (${g.title})`, f: x.code })));
			this.pick(__("Insert a Code"), list, (x) => done(x.f));
		});
	}

	type_code(code) {
		const box = this.$(".gpst-ins textarea[data-i=x]")[0];
		if (!box) return;
		const at = this.caret == null ? box.value.length : Math.min(this.caret, box.value.length);
		this.edit((b) => (b.x = box.value.slice(0, at) + code + box.value.slice(at)));
		this.caret = at + code.length;
	}

	// ---- code list -------------------------------------------------------------------------
	tab(view) {
		this.view = view;
		this.$("[data-tab]").each((_, b) => void b.classList.toggle("on", b.dataset.tab === view));
		this.$("[data-view]").each((_, v) => void (v.style.display = v.dataset.view === view ? "" : "none"));
		if (view === "codes") this.codes();
		else this.fit();
	}

	codes() {
		this.call("get_codes", { doctype: this.doctype, layout: JSON.stringify(this.layout), docname: this.docname }).then((r) => {
			if (!r) return;
			this.code_data = r;
			const box = this.$(".gpst-codes");
			const term = box.find("input").val() || "";
			box.html(`<div class="top"><input type="text" placeholder="${__("Search a text, field or code, for example VAT")}" value="${this.esc(term)}">
				<button class="btn btn-default btn-sm" data-a="csv">${__("Download CSV")}</button><button class="btn btn-default btn-sm" data-a="print_codes">${__("Print List")}</button></div>
				<p>${__("Click a code to copy it.")} ${r.docname ? __("Values are from {0}.", [`<b>${this.esc(r.docname)}</b>`]) : __("Values are from a sample voucher.")}</p>
				<div class="jump"></div><div class="body"></div>`);
			this.draw_codes(term);
		});
	}

	draw_codes(term) {
		const t = term.toLowerCase().trim();
		const hit = (...x) => !t || x.join(" ").toLowerCase().includes(t);
		const code = (c) => (c.includes("{{") ? `<code title="${__("Click to copy")}">${this.esc(c)}</code>` : this.esc(c));
		const out = [];
		const jump = [];
		const add = (key, title, where, head, rows) => {
			if (!rows.length) return;
			jump.push(`<button data-jump="${key}">${this.esc(title)} (${rows.length})</button>`);
			out.push(`<h4 data-g="${key}">${this.esc(title)}</h4><p>${this.esc(where)}</p><div class="wrap"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`);
		};
		add(
			"places",
			__("On this print now"),
			__("Every place on the open layout, the text it prints and the code behind it"),
			[__("Place"), __("Text"), __("Code"), __("Prints now")],
			this.code_data.places
				.filter((p) => hit(p.place, p.text, p.code, p.value))
				.map((p) => `<tr><td>${this.esc(__(p.place))}</td><td>${this.esc(p.text)}</td><td>${code(p.code)}</td><td class="v" title="${this.esc(p.value)}">${this.esc(p.value)}</td></tr>`)
		);
		this.code_data.groups.forEach((g) =>
			add(
				g.key,
				g.title,
				__("Use in: {0}", [__(g.where)]) + (g.loop ? ` · ${__("In ERPNext's own editor put the row codes between")} ${g.loop}` : ""),
				[__("Text"), __("Studio code"), __("Code for Letter Head and ERPNext Print Format"), __("Prints now")],
				g.rows
					.filter((x) => hit(x.label, x.code, x.field, x.value))
					.map((x) => `<tr><td>${this.esc(x.label)}${x.custom ? `<span class="tag">${__("custom")}</span>` : ""}</td><td>${code(x.code)}</td><td>${code(x.native)}</td><td class="v" title="${this.esc(x.value)}">${this.esc(x.value)}</td></tr>`)
			)
		);
		this.$(".gpst-codes .jump").html(jump.join(""));
		this.$(".gpst-codes .body").html(out.join("") || `<p style="padding:20px 0">${__("Nothing found")}</p>`);
	}

	bind_codes() {
		const box = this.$(".gpst-codes");
		box.on("input", ".top input", (e) => this.draw_codes(e.target.value));
		box.on("click", "code", (e) => frappe.utils.copy_to_clipboard(e.currentTarget.textContent));
		box.on("click", "[data-jump]", (e) => {
			const el = box.find("[data-g]").filter((_, h) => h.dataset.g === e.currentTarget.dataset.jump)[0];
			el && el.scrollIntoView({ behavior: "smooth", block: "center" });
		});
		box.on("click", "[data-a=csv]", () => {
			const rows = [[__("Place / Table"), __("Text"), __("Studio code"), __("ERPNext code"), __("Prints now")]];
			this.code_data.places.forEach((p) => rows.push([`${__("On this print")}: ${p.place}`, p.text, p.code, "", p.value]));
			this.code_data.groups.forEach((g) => g.rows.forEach((x) => rows.push([g.title, x.label, x.code, x.native, x.value])));
			frappe.tools.downloadify(rows, null, `Code List ${this.doctype}`);
		});
		box.on("click", "[data-a=print_codes]", () => {
			const w = window.open("", "_blank");
			if (!w) return frappe.msgprint(__("Please allow pop-ups to print the list."));
			w.document.write(`<title>Code List - ${this.esc(this.doctype)}</title><style>body{font:12px sans-serif;margin:20px}table{width:100%;border-collapse:collapse;margin-bottom:14px}td,th{border:1px solid #ccc;padding:4px 6px;text-align:left}th{background:#eee}h4{margin:14px 0 2px}p{margin:0 0 6px;color:#555}tr{page-break-inside:avoid}.tag{color:#777}</style><h2>${this.esc(__(this.doctype))}: Code List</h2>${box.find(".body").html()}`);
			w.document.close();
			setTimeout(() => w.print(), 300);
		});
	}

	// ---- actions ---------------------------------------------------------------------------
	save() {
		if (!this.name) return this.create();
		return this.call("save_draft", { name: this.name, layout: JSON.stringify(this.layout) }, true).then((info) => {
			if (!info) return;
			this.info = info;
			this.set_dirty(false);
			frappe.show_alert({ message: __("Draft saved. Prints do not change until you publish."), indicator: "green" });
			return this.reload_rows();
		});
	}

	publish() {
		if (!this.name) return this.create();
		const go = () =>
			this.call("publish", { name: this.name, layout: JSON.stringify(this.layout) }, true).then((info) => {
				if (!info) return;
				this.info = info;
				this.set_dirty(false);
				this.reload_rows();
				frappe.show_alert({ message: info.company ? __("Published for {0}.", [info.company]) : __("Published. It is in the Print screen as {0}.", [info.print_format]), indicator: "green" }, 7);
			});
		if ((this.missing || []).length) {
			frappe.confirm(`${__("A tax invoice normally shows these, but this layout does not:")}<br><b>${this.missing.map((m) => this.esc(__(m))).join("<br>")}</b><br><br>${__("Publish anyway?")}`, go);
		} else {
			go();
		}
	}

	create(copy) {
		const d = new frappe.ui.Dialog({
			title: copy ? __("Copy this Layout") : __("New Layout"),
			fields: [
				{ fieldtype: "Data", fieldname: "title", label: __("Name"), reqd: 1, default: copy && this.name ? `${this.name} ${__("Copy")}` : "", description: __("This name appears in the Print screen") },
				{ fieldtype: "Link", fieldname: "company", label: __("Only for Company"), options: "Company", description: __("Optional. Vouchers of this company then use it automatically in place of the general layout.") },
			],
			primary_action_label: __("Create"),
			primary_action: (v) => {
				d.hide();
				this.call("create", { doctype: this.doctype, title: v.title, company: v.company, layout: JSON.stringify(this.layout) }, true).then((info) => {
					if (!info) return;
					this.call("get_layouts", { doctype: this.doctype }).then((rows) => {
						this.rows = rows;
						this.use(info);
					});
				});
			},
		});
		d.show();
	}

	margins() {
		const m = this.layout.margins;
		const field = (f, label) => ({ fieldtype: "Float", fieldname: f, label: `${label} (mm)`, default: m[f] });
		const d = new frappe.ui.Dialog({
			title: __("Page Margins"),
			fields: [field("top", __("Top")), field("bottom", __("Bottom")), { fieldtype: "Column Break" }, field("left", __("Left")), field("right", __("Right"))],
			primary_action_label: __("Apply"),
			primary_action: (v) => {
				d.hide();
				this.change((l) => ["top", "right", "bottom", "left"].forEach((s) => (l.margins[s] = Math.min(60, Math.max(0, v[s] || 0)))));
			},
		});
		d.show();
	}

	versions() {
		const list = (this.info && this.info.history) || [];
		if (!list.length) return frappe.msgprint(__("There is no older published version yet."));
		const d = new frappe.ui.Dialog({ title: __("Older Versions"), fields: [{ fieldtype: "HTML", fieldname: "box" }] });
		d.fields_dict.box.$wrapper
			.html(`<div class="gpst-pick">${list.map((h, i) => `<button data-n="${i}"><span>${frappe.datetime.str_to_user(h.on)}</span><small>${this.esc(h.by)}</small></button>`).join("")}</div><p class="text-muted" style="margin-top:8px">${__("It opens as a draft. Publish it to use it again.")}</p>`)
			.on("click", "[data-n]", (e) => {
				d.hide();
				this.call("restore", { name: this.name, index: e.currentTarget.dataset.n }, true).then((info) => info && this.use(info));
			});
		d.show();
	}

	set_default() {
		if (!this.name) return this.create();
		this.call("set_default", { name: this.name }, true).then((info) => {
			if (!info) return;
			this.info = info;
			// the desk keeps its own copy of the default
			const meta = frappe.get_meta(this.doctype);
			if (meta) meta.default_print_format = info.print_format;
			frappe.show_alert({ message: __("{0} is now the default print.", [info.print_format]), indicator: "green" });
			this.reload_rows();
		});
	}

	test_pdf() {
		if (!this.name) return this.create();
		const go = () => {
			const args = new URLSearchParams({ name: this.name });
			if (this.docname) args.set("docname", this.docname);
			window.open(`/api/method/green_print_studio.studio.draft_pdf?${args}`);
		};
		this.dirty ? this.save().then(go) : go();
	}

	remove() {
		if (!this.name) return;
		frappe.confirm(__("Delete {0}? Its entry in the Print screen goes too.", [`<b>${this.esc(this.name)}</b>`]), () =>
			this.call("delete", { name: this.name }, true).then(() => {
				this.dirty = false;
				this.layout = null;
				this.open(this.doctype);
			})
		);
	}
}
