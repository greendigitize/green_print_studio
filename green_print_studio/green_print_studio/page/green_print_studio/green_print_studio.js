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

// What the Table block can do with its rows, columns and cells. `s` is the selected range {r, c, r2, c2}.
const GreenTable = {
	look: ["al", "va", "ff", "bd", "it", "un", "sz", "fg", "bg", "nb"],

	make(rows, cols) {
		return { cw: Array(cols).fill(100 / cols), rows: Array.from({ length: rows }, () => ({ h: 24, c: Array.from({ length: cols }, () => ({})) })), bw: 1, bc: "", pad: 4 };
	},

	owners(b) {
		const own = b.rows.map((row) => row.c.map(() => null));
		b.rows.forEach((row, r) =>
			row.c.forEach((cell, c) => {
				if (own[r][c]) return;
				for (let i = r; i < Math.min(b.rows.length, r + (cell.rs || 1)); i++) for (let j = c; j < Math.min(row.c.length, c + (cell.cs || 1)); j++) own[i][j] = [r, c];
			})
		);
		return own;
	},

	// the range grows until no merged cell is cut through
	range(b, s) {
		const max_r = b.rows.length - 1;
		const max_c = b.cw.length - 1;
		const clamp = (v, m) => Math.max(0, Math.min(m, v));
		const out = { r: clamp(Math.min(s.r, s.r2), max_r), c: clamp(Math.min(s.c, s.c2), max_c), r2: clamp(Math.max(s.r, s.r2), max_r), c2: clamp(Math.max(s.c, s.c2), max_c) };
		const own = this.owners(b);
		for (let again = true; again; ) {
			again = false;
			for (let i = out.r; i <= out.r2; i++)
				for (let j = out.c; j <= out.c2; j++) {
					const [r, c] = own[i][j];
					const cell = b.rows[r].c[c];
					const r2 = r + (cell.rs || 1) - 1;
					const c2 = c + (cell.cs || 1) - 1;
					if (r < out.r || c < out.c || r2 > out.r2 || c2 > out.c2) {
						Object.assign(out, { r: Math.min(r, out.r), c: Math.min(c, out.c), r2: Math.max(r2, out.r2), c2: Math.max(c2, out.c2) });
						again = true;
					}
				}
		}
		return out;
	},

	cells(b, s) {
		const g = this.range(b, s);
		const own = this.owners(b);
		const out = [];
		for (let i = g.r; i <= g.r2; i++) for (let j = g.c; j <= g.c2; j++) if (own[i][j][0] === i && own[i][j][1] === j) out.push(b.rows[i].c[j]);
		return out;
	},

	each_owner(b, fn) {
		const own = this.owners(b);
		b.rows.forEach((row, r) => row.c.forEach((cell, c) => own[r][c][0] === r && own[r][c][1] === c && fn(cell, r, c)));
	},

	styled(cell) {
		return Object.fromEntries(this.look.filter((k) => cell && cell[k]).map((k) => [k, cell[k]]));
	},

	add_row(b, at, like) {
		this.each_owner(b, (cell, r) => r < at && r + (cell.rs || 1) > at && cell.rs++);
		const row = { h: b.rows[like].h, c: b.rows[like].c.map((c) => this.styled(c)) };
		if (b.rows[at] && b.rows[at].hd) row.hd = 1;
		b.rows.splice(at, 0, row);
	},

	add_col(b, at, like) {
		this.each_owner(b, (cell, r, c) => c < at && c + (cell.cs || 1) > at && cell.cs++);
		b.rows.forEach((row) => row.c.splice(at, 0, this.styled(row.c[like])));
		b.cw.splice(at, 0, b.cw[like]);
		this.even(b);
	},

	even(b) {
		const sum = b.cw.reduce((a, w) => a + w, 0);
		b.cw = b.cw.map((w) => (w * 100) / sum);
	},

	drop_rows(b, from, to) {
		for (let r = to; r >= from; r--) {
			this.each_owner(b, (cell, i, c) => {
				if (!(cell.rs > 1) || i > r || i + cell.rs <= r) return;
				if (i === r) b.rows[r + 1].c[c] = Object.assign({}, cell, { rs: cell.rs - 1 });
				else cell.rs--;
			});
			b.rows.splice(r, 1);
		}
	},

	drop_cols(b, from, to) {
		for (let k = to; k >= from; k--) {
			this.each_owner(b, (cell, r, c) => {
				if (!(cell.cs > 1) || c > k || c + cell.cs <= k) return;
				if (c === k) b.rows[r].c[k + 1] = Object.assign({}, cell, { cs: cell.cs - 1 });
				else cell.cs--;
			});
			b.rows.forEach((row) => row.c.splice(k, 1));
			b.cw.splice(k, 1);
		}
		this.even(b);
	},

	merge(b, s) {
		const g = this.range(b, s);
		const list = this.cells(b, s);
		const first = b.rows[g.r].c[g.c];
		const text = list.map((c) => c.x).filter(Boolean).join("\n");
		const picture = list.find((c) => c.img);
		if (picture && picture !== first) Object.assign(first, { img: picture.img, ih: picture.ih });
		for (let i = g.r; i <= g.r2; i++) for (let j = g.c; j <= g.c2; j++) if (i !== g.r || j !== g.c) b.rows[i].c[j] = this.styled(b.rows[i].c[j]);
		first.x = text;
		first.cs = g.c2 - g.c + 1;
		first.rs = g.r2 - g.r + 1;
	},

	split(b, s) {
		this.cells(b, s).forEach((c) => {
			delete c.cs;
			delete c.rs;
		});
	},

	// a line belongs to the two cells beside it, so both are told
	border(b, s, sides, on) {
		const g = this.range(b, s);
		const own = this.owners(b);
		const set = (r, c, side) => {
			if (!own[r] || !own[r][c]) return;
			const cell = b.rows[own[r][c][0]].c[own[r][c][1]];
			cell.nb = [...new Set((cell.nb || "") + side)].filter((x) => !on || x !== side).join("");
		};
		for (let i = g.r; i <= g.r2; i++)
			for (let j = g.c; j <= g.c2; j++) {
				const all = sides === "all";
				if (all || (sides === "t" && i === g.r)) set(i, j, "t"), on && set(i - 1, j, "b");
				if (all || (sides === "b" && i === g.r2)) set(i, j, "b"), on && set(i + 1, j, "t");
				if (all || (sides === "l" && j === g.c)) set(i, j, "l"), on && set(i, j - 1, "r");
				if (all || (sides === "r" && j === g.c2)) set(i, j, "r"), on && set(i, j + 1, "l");
			}
	},

	// tab separated text, the way Excel puts it on the clipboard
	paste(b, r, c, text) {
		const lines = text.replace(/\r/g, "").replace(/\n$/, "").split("\n").map((l) => l.split("\t"));
		while (b.rows.length < Math.min(60, r + lines.length)) this.add_row(b, b.rows.length, b.rows.length - 1);
		while (b.cw.length < Math.min(20, c + Math.max(...lines.map((l) => l.length)))) this.add_col(b, b.cw.length, b.cw.length - 1);
		lines.forEach((l, i) => l.forEach((x, j) => b.rows[r + i] && b.rows[r + i].c[c + j] && (b.rows[r + i].c[c + j].x = x.trim())));
	},

	invoice(kind, color) {
		const head = (x, al) => ({ x, al, bd: 1, bg: color, fg: "#ffffff", va: "middle" });
		const row = (c, extra) => Object.assign({ h: 24, c }, extra);
		if (kind === "ledger" || kind === "qty") {
			const cols = kind === "qty"
				? [["#", "{{ item.line_no }}", "", 6], ["Item", "{{ item.item_name }}", "", 58], ["Qty", "{{ item.qty }}", "right", 18], ["UOM", "{{ item.uom }}", "", 18]]
				: [["Account", "{{ item.account }}", "", 30], ["Description", "{{ item.description }}", "", 34], ["Debit", "{{ item.debit }}", "right", 18], ["Credit", "{{ item.credit }}", "right", 18]];
			return { cw: cols.map((c) => c[3]), bw: 1, bc: "", pad: 4, rows: [row(cols.map((c) => head(c[0], c[2])), { hd: 1 }), row(cols.map((c) => ({ x: c[1], al: c[2] })), { each: 1 })] };
		}
		const cols = [["#", "line_no", "", 5], ["Item", "item_name", "", 35], ["Qty", "qty", "right", 9], ["UOM", "uom", "", 10], ["Rate", "rate", "right", 12], ["VAT", "vat_amount", "right", 13], ["Amount", "amount", "right", 16]];
		const total = (label, code, last) => row([Object.assign({ x: label, al: "right", cs: 5, bd: last }, last && { bg: color, fg: "#ffffff" }), {}, {}, {}, {}, Object.assign({ x: `{{ ${code} }}`, al: "right", cs: 2, bd: 1 }, last && { bg: color, fg: "#ffffff" }), {}]);
		return {
			cw: cols.map((c) => c[3]), bw: 1, bc: "", pad: 4,
			rows: [row(cols.map((c) => head(c[0], c[2])), { hd: 1 }), row(cols.map((c) => ({ x: `{{ item.${c[1]} }}`, al: c[2] })), { each: 1 }), total("Total before VAT", "total_before_vat"), total("VAT", "vat_total"), total("Total {{ currency }}", "grand_total", 1)],
		};
	},
};

const GREEN_PICTURES = ["qr", "logo", "bar"];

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
		if (this.undo.length > 100) this.undo.shift();
		this.redo = [];
		// from here on the places are the ones seen on the screen
		if (this.is_free() && !this.pending) this.put(this.measure());
	}

	set_dirty(value) {
		this.dirty = value;
		this.$("[data-a=save]").toggleClass("on", !!value);
		const status = this.info ? this.info.status : "";
		const text = value ? __("Not saved") : __(status || "Draft");
		this.page.set_indicator(text, value ? "orange" : status === "Published" ? "green" : "blue");
	}

	change(fn, options) {
		this.close_editor();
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
				<div class="gpst-tool">
					<button data-a="undo" title="${__("Back")} (Ctrl+Z)" aria-label="${__("Back")}"><svg viewBox="0 0 24 24"><path d="M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3"/></svg></button>
					<button data-a="save" title="${__("Save")} (Ctrl+S)">${__("Save")}</button>
					<button data-a="redo" title="${__("Forward")} (Ctrl+Y)" aria-label="${__("Forward")}"><svg viewBox="0 0 24 24"><path d="m15 14 5-5-5-5M20 9H10a6 6 0 0 0 0 12h3"/></svg></button>
					<i></i>
					<button data-a="save_as" title="${__("Keeps this design under a new name. The original stays as it was saved")}">${__("Save As")}</button>
					<button data-a="reset" title="${__("The design as it was after the installation")}">${__("Reset")}</button>
					<i></i>
					<button data-a="full" title="${__("More room for the paper")}">${__("Full Page")}</button>
					<button data-a="publish" class="gpst-pub">${__("Publish")}</button>
				</div>
				<div class="gpst-tabs"><button data-tab="design" class="on">${__("Design")}</button><button data-tab="codes">${__("Code List")}</button></div>
			</div>
			<div data-view="design">
				<div class="gpst-samples"><span>${__("Samples")}</span>${Object.entries(this.boot.designs)
					.map(([k, l]) => `<button data-design="${k}">${this.esc(__(l))}</button>`)
					.join("")}</div>
				<div class="gpst-work">
					<div class="gpst-pane gpst-pal"><h5>${__("Blocks")}</h5>${Object.entries(this.boot.blocks)
						.map(([k, l]) => `<button data-t="${k}">${this.esc(__(l))}</button>`)
						.join("")}<p>${__("Drag a block to any place on the paper, or click it to add it. Then pull its corners to change the size.")}</p></div>
					<div class="gpst-desk">
						<div class="gpst-fit"><div class="gpst-paper"></div></div></div>
					<div class="gpst-pane gpst-ins"></div>
				</div>
			</div>
			<div data-view="codes" style="display:none"><div class="gpst-codes"></div></div>
			<div class="gpst-foot"><span>greendigitize@gmail.com by HAFIZ SAQIB</span><span>Made with 💝 from Pakistan</span></div>`);
		this.ghost = $('<div class="gpst-ghost"></div>').appendTo(document.body);
		this.paper = this.$(".gpst-paper")[0];
		this.shadow = this.paper.attachShadow({ mode: "open" });
		// new sizes are tried out here first, so the visible paper does not jump
		this.trial = $('<div class="gpst-trial"></div>').appendTo(this.root)[0].attachShadow({ mode: "open" });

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

		const menu = [
			[__("Test PDF"), () => this.test_pdf()],
			[__("Use as Default Print"), () => this.set_default()],
			[__("New Layout"), () => this.create()],
			[__("Save As"), () => this.create(true)],
			[__("Page Margins"), () => this.margins()],
			[__("Older Versions"), () => this.versions()],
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
			else
				this.change((l) => {
					l[key] = value;
					// another paper width: the blocks follow each other again until they are placed anew
					if (key === "paper") l.blocks.forEach((b) => b.g && ((b.w = b.g.w <= 60 ? "half" : "full"), delete b.g, delete b.fh));
				});
		});
		root.on("click", "[data-tab]", (e) => this.tab(e.currentTarget.dataset.tab));
		root.on("click", "[data-a=undo]", () => this.step(this.undo, this.redo));
		root.on("click", "[data-a=redo]", () => this.step(this.redo, this.undo));
		root.on("click", "[data-a=save]", () => this.save());
		root.on("click", "[data-a=reset]", () => this.reset());
		root.on("click", "[data-a=save_as]", () => this.when_ready(() => this.create(true)));
		root.on("click", "[data-a=publish]", () => this.publish());
		root.on("click", "[data-a=full]", () => this.full(!root.hasClass("full")));
		$(document).on("page-change", () => frappe.get_route()[0] !== "green-print-studio" && this.full(false));
		document.addEventListener("scroll", () => this.place_panes(), true);
		// v15 slides its page title in and out a moment after scrolling: follow it all the way
		const follow = (e) => {
			if (!(e.target.classList && e.target.classList.contains("page-head"))) return;
			const end = Date.now() + 700;
			const step = () => {
				this.place_panes();
				if (Date.now() < end) setTimeout(step, 30);
			};
			step();
		};
		document.addEventListener("transitionrun", follow);
		window.addEventListener("resize", () => this.place_panes());
		root.on("click", "[data-design]", (e) => this.apply_sample(e.currentTarget.dataset.design));
		root.on("click", "[data-t]", (e) => {
			if (this.swallow) return;
			this.insert(e.currentTarget.dataset.t);
		});
		this.bind_inspector();
		this.bind_drag();
		this.bind_codes();
		$(document).on("keydown.gpst", (e) => this.key(e));
		$(document).on("copy.gpst paste.gpst", (e) => this.clipboard(e.originalEvent));
	}

	here(e) {
		const at = (e.composedPath && e.composedPath()[0]) || e.target;
		return frappe.get_route()[0] === "green-print-studio" && this.layout && this.view !== "codes" && !window.cur_dialog?.display && !$(at).is("input,textarea,select,[contenteditable]");
	}

	key(e) {
		const o = e.originalEvent;
		const ctrl = e.ctrlKey || e.metaKey;
		const key = (e.key || "").toLowerCase();
		const done = () => (e.preventDefault(), e.stopPropagation());
		if (frappe.get_route()[0] !== "green-print-studio" || !this.layout) return;
		if (ctrl && key === "s" && !window.cur_dialog?.display) {
			done();
			this.close_editor(true);
			return this.save();
		}
		if (key === "escape" && this.drag) return this.drag_stop();
		if (!this.here(o)) return;
		if (ctrl && (key === "y" || (key === "z" && e.shiftKey))) return done(), this.step(this.redo, this.undo);
		if (ctrl && key === "z") return done(), this.step(this.undo, this.redo);
		const b = this.block();
		if (!b) return;
		if (b.t === "table" && this.cells) {
			const s = this.cells;
			const move = { arrowup: [-1, 0], arrowdown: [1, 0], arrowleft: [0, -1], arrowright: [0, 1] }[key];
			if (move) {
				done();
				const r = Math.max(0, Math.min(b.rows.length - 1, s.r2 + move[0]));
				const c = Math.max(0, Math.min(b.cw.length - 1, s.c2 + move[1]));
				return this.pick_cells(e.shiftKey ? { ...s, r2: r, c2: c } : { r, c, r2: r, c2: c });
			}
			if (key === "tab") return done(), this.next_cell(e.shiftKey ? -1 : 1);
			if (key === "escape") return done(), this.pick_cells(null);
			if (key === "enter" || key === "f2") return done(), this.edit_cell(s.r, s.c);
			if (key === "delete" || key === "backspace") return done(), this.style_cells((c) => (delete c.x, delete c.img));
			if (!ctrl && !e.altKey && e.key.length === 1) return done(), this.edit_cell(s.r, s.c, e.key);
			return;
		}
		if (this.piece_key()) {
			if (key === "enter" || key === "f2") return done(), this.edit_piece(this.piece_key());
			if (key === "escape") return done(), this.pick_piece(null);
			if (key === "delete" || key === "backspace") return done(), this.set_piece(this.piece_key(), "");
		}
		if (key === "delete") done(), this.remove_block();
	}

	clipboard(e) {
		const b = this.block();
		if (!this.here(e) || !b || b.t !== "table" || !this.cells) return;
		const g = GreenTable.range(b, this.cells);
		if (e.type === "copy") {
			if (String(window.getSelection())) return;
			e.clipboardData.setData("text/plain", b.rows.slice(g.r, g.r2 + 1).map((row) => row.c.slice(g.c, g.c2 + 1).map((c) => (c.x || "").replace(/\s+/g, " ")).join("\t")).join("\n"));
		} else {
			const text = e.clipboardData.getData("text/plain");
			if (!text) return;
			this.edit((t) => GreenTable.paste(t, g.r, g.c, text));
		}
		e.preventDefault();
	}

	leave(go, stay) {
		if (!this.dirty) return go();
		frappe.confirm(__("Your changes are not saved. Continue without saving?"), go, stay);
	}

	step(from, to) {
		if (!from.length) return;
		this.close_editor();
		to.push(JSON.stringify(this.layout));
		this.layout = JSON.parse(from.pop());
		this.lead = null;
		if (!this.block()) this.sel = this.cells = null;
		this.refresh();
	}

	// the Studio over the whole window
	full(on) {
		if (this.root.hasClass("full") === !!on) return;
		this.close_editor(true);
		this.root.toggleClass("full", !!on);
		document.body.classList.toggle("gpst-full", !!on);
		this.$("[data-a=full]").text(on ? __("Exit Full Page") : __("Full Page"));
		this.fit();
	}

	// The lists left and right stay beside the paper and scroll on their own
	place_panes() {
		if (this.placing) return;
		this.placing = requestAnimationFrame(() => {
			this.placing = null;
			const work = this.$(".gpst-work")[0];
			if (!work || !work.offsetParent) return;
			let box = work.parentElement;
			while (box && box !== document.body && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
			const own = box && box !== document.body && box !== document.documentElement ? box.getBoundingClientRect() : { top: 0, bottom: window.innerHeight };
			const from = Math.max(0, own.top);
			let head = from;
			if (!this.root.hasClass("full")) {
				document.querySelectorAll(".navbar, .page-head").forEach((el) => {
					const r = el.getBoundingClientRect();
					if (r.height && r.top <= from + 80 && r.bottom > head && /sticky|fixed/.test(getComputedStyle(el).position)) head = r.bottom;
				});
			}
			// the row with Save and Publish stays on top, the lists begin below it
			const bar = this.$(".gpst-bar")[0];
			$(bar).find("select").each((_, el) => void (el.title = el.selectedOptions[0] ? el.selectedOptions[0].text : ""));
			bar.classList.remove("wrap");
			bar.classList.toggle("wrap", bar.scrollWidth > bar.clientWidth + 1);
			const stuck = getComputedStyle(bar).position === "sticky" ? bar.offsetHeight : 0;
			const top = Math.max(work.getBoundingClientRect().top, head + stuck);
			this.root[0].style.setProperty("--gpst-top", `${Math.round(head - own.top)}px`);
			this.root[0].style.setProperty("--gpst-list", `${Math.round(head - own.top) + stuck}px`);
			this.root[0].style.setProperty("--gpst-high", `${Math.max(220, Math.round(Math.min(own.bottom, window.innerHeight, work.getBoundingClientRect().bottom) - top - 6))}px`);
		});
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
		this.sel = this.cells = this.lead = null;
		this.saved = JSON.stringify(this.layout);
		this.list_layouts();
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
		this.set_dirty(JSON.stringify(this.layout) !== this.saved);
		this.$("[data-k=lang]").val(this.layout.lang);
		this.$("[data-k=paper]").val(this.layout.paper);
		this.$("[data-a=undo]").prop("disabled", !this.undo.length);
		this.$("[data-a=redo]").prop("disabled", !this.redo.length);
		this.$("[data-design]").each((_, b) => void b.classList.toggle("on", b.dataset.design === this.layout.design));
		if (!o.keep_inspector) this.inspector();
		if (o.wait) {
			clearTimeout(this.timer);
			this.pending = true;
			this.timer = setTimeout(() => this.preview(), o.wait);
		} else {
			this.preview();
		}
	}

	preview() {
		if (!this.layout) return;
		clearTimeout(this.timer);
		if (this.view === "codes") this.codes();
		const ticket = ++this.request;
		const old = () => ticket !== this.request;
		this.pending = true;
		$(this.paper).addClass("busy");
		this.call("preview", { doctype: this.doctype, layout: JSON.stringify(this.layout), docname: this.docname }).then(async (r) => {
			if (old()) return;
			if (r) {
				this.missing = r.missing;
				if (this.lead && this.is_free()) {
					await this.draw(this.trial, r);
					if (old()) return;
					const again = this.settle(this.measure(this.trial), this.lead);
					// a block that had to become wider has a new height, so it is tried once more
					if (!this.widened) this.lead = null;
					this.widened = false;
					this.trial.innerHTML = "";
					if (again) return this.preview();
				}
				this.drag_stop();
				await this.draw(this.shadow, r);
				if (old()) return;
			}
			this.pending = false;
			if (!this.is_free()) this.lead = null;
			$(this.paper).removeClass("busy");
			this.mark();
			this.fit();
			// the pane shows what is on the paper now, but never takes a box away while someone types in it
			if (this.block() && !$(document.activeElement).closest(".gpst-ins").filter((_, el) => $(document.activeElement).is("textarea,input[type=text],input[type=number],input[type=color],input[type=range]")).length) this.inspector();
			if (this.want_cell) {
				const [row, col] = this.want_cell;
				this.want_cell = null;
				this.edit_cell(row, col);
			}
		});
	}

	draw(root, r) {
		const thermal = this.layout.paper === "80mm";
		const m = this.layout.margins;
		root.innerHTML = `<style>:host{all:initial}${r.css}
			.sheet{position:relative;width:${thermal ? "80mm" : "210mm"};min-height:${thermal ? "60mm" : "297mm"};padding:${m.top}mm ${m.right}mm ${m.bottom}mm ${m.left}mm;box-sizing:border-box}
			[data-i]{position:relative;cursor:move;user-select:none;-webkit-user-select:none}
			[data-i]:hover{outline:1.5px dashed #e4553d;outline-offset:1px}
			[data-i].sel{outline:2px solid #e4553d;outline-offset:1px}
			.grip{position:absolute;left:50%;margin-left:-26px;top:-25px;width:52px;text-align:center;background:#e4553d;color:#fff;font:700 11px/19px sans-serif;border-radius:6px;cursor:move;touch-action:none;z-index:6}
			[data-i].sel [data-p]{cursor:text}[data-i].sel [data-p]:hover{outline:1px solid #92D050;outline-offset:1px}
			[data-p].ps{outline:2px solid #3d8a1f!important;outline-offset:1px;background-color:rgba(146,208,80,.25)}
			.hz{position:absolute;width:11px;height:11px;margin:-6px;background:#fff;border:2px solid #e4553d;border-radius:3px;box-sizing:border-box;touch-action:none;z-index:5}
			.hz::after{content:"";position:absolute;inset:-6px}
			.cl,.rl{position:absolute;z-index:4;touch-action:none}
			.cl{width:9px;margin-left:-5px;top:0;bottom:0;cursor:col-resize}.rl{height:9px;margin-top:-5px;left:0;right:0;cursor:row-resize}
			.cl:hover,.rl:hover,.cl.on,.rl.on{background:rgba(228,85,61,.45)}
			[data-i].sel td[data-r]{cursor:cell}
			td.cs{box-shadow:inset 0 0 0 100px rgba(146,208,80,.28),inset 0 0 0 1.5px #3d8a1f}
			.tb td[data-r]{outline:1px dotted #c9d3cf;outline-offset:-1px}
			.land{position:absolute;z-index:8;pointer-events:none;border:2px dashed #3d8a1f;background:rgba(146,208,80,.25);border-radius:3px;box-sizing:border-box}
			.land.swap{border:2.5px solid #1d4e89;background:rgba(29,78,137,.2)}
			.land b{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);background:#12301f;color:#fff;font:700 11px/20px sans-serif;padding:0 9px;border-radius:5px;white-space:nowrap}
			.land.swap b{background:#1d4e89}
			.cell-edit{position:absolute;z-index:9;box-sizing:border-box;margin:0;border:2px solid #3d8a1f;border-radius:0;outline:0;padding:3px 4px;background:#fff;color:#111;font:12px/1.35 'GPS Sans','GPS Arabic',sans-serif;resize:none;overflow:auto}
			.blank{font:14px sans-serif;color:#667;text-align:center;padding:60px 20px}
			</style><div class="sheet">${this.layout.blocks.length ? r.html : `<div class="gps"><div class="fw"><div class="blank">${__("Empty paper. Drag a block here.")}</div></div></div>`}</div>`;
		const images = [...root.querySelectorAll("img")].filter((i) => !i.complete);
		return Promise.all(images.map((i) => new Promise((ok) => ((i.onload = i.onerror = ok), setTimeout(ok, 3000)))));
	}

	mark() {
		this.shadow.querySelectorAll(".grip,.hz,.cl,.rl").forEach((el) => el.remove());
		this.shadow.querySelectorAll("td.cs").forEach((el) => el.classList.remove("cs"));
		this.shadow.querySelectorAll(".ps").forEach((el) => el.classList.remove("ps"));
		let chosen = null;
		this.shadow.querySelectorAll("[data-i]").forEach((el) => {
			const on = +el.dataset.i === this.sel;
			el.classList.toggle("sel", on);
			if (on) chosen = el;
		});
		if (chosen) {
			const b = this.block();
			if (this.piece_key()) chosen.querySelectorAll(`[data-p="${this.piece_key()}"]`).forEach((el) => el.classList.add("ps"));
			let html = `<span class="grip">${__("Drag")}</span>`;
			for (const d of ["nw", "n", "ne", "e", "se", "s", "sw", "w"]) {
				const x = d.includes("w") ? 0 : d.includes("e") ? 100 : 50;
				const y = d.includes("n") ? 0 : d.includes("s") ? 100 : 50;
				html += `<span class="hz" data-h="${d}" style="left:${x}%;top:${y}%;cursor:${d}-resize"></span>`;
			}
			if (b && b.t === "table") {
				const table = chosen.querySelector(".tb");
				let at = 0;
				b.cw.slice(0, -1).forEach((w, i) => (html += `<span class="cl" data-cl="${i}" style="left:${(at += w)}%"></span>`));
				this.table_rows(table).forEach((tr, i) => tr && (html += `<span class="rl" data-rl="${i}" style="top:${tr.offsetTop + tr.offsetHeight}px"></span>`));
				if (this.cells) {
					const g = GreenTable.range(b, this.cells);
					table.querySelectorAll("td[data-r]").forEach((td) => td.classList.toggle("cs", +td.dataset.r >= g.r && +td.dataset.r <= g.r2 && +td.dataset.k >= g.c && +td.dataset.k <= g.c2));
				}
			}
			chosen.insertAdjacentHTML("beforeend", html);
		}
		this.show_size();
	}

	// first printed line of every row of the table; a row that lies fully under merged cells has none
	table_rows(table) {
		const out = [];
		table.querySelectorAll("td[data-r]").forEach((td) => (out[+td.dataset.r] = out[+td.dataset.r] || td.parentNode));
		return out;
	}

	select(id, cells) {
		if (id !== this.sel) {
			this.caret = null;
			this.$(".gpst-ins").scrollTop(0);
		}
		this.sel = id;
		this.piece = null;
		this.cells = cells || null;
		this.mark();
		this.inspector();
	}

	fit() {
		const desk = this.$(".gpst-desk")[0];
		const width = desk.clientWidth - 2 * parseFloat(getComputedStyle(desk).paddingLeft);
		const w = this.paper.offsetWidth;
		if (!w || width <= 0) return;
		const z = Math.min(this.root.hasClass("full") ? 1.6 : 1.15, width / w);
		this.paper.style.transform = `scale(${z})`;
		this.$(".gpst-fit").css({ width: w * z, height: this.paper.offsetHeight * z });
		this.place_panes();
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
		if (t === "table") Object.assign(block, GreenTable.make(3, 4));
		return block;
	}

	default_cols() {
		const main = this.layout.blocks.find((b) => b.t === "items");
		if (main) return JSON.parse(JSON.stringify(main.cols));
		return this.fields.columns.some((c) => c.f === "debit" && !this.fields.columns.some((x) => x.f === "qty"))
			? [{ f: "account" }, { f: "description" }, { f: "debit" }, { f: "credit" }]
			: [{ f: "_idx" }, { f: "_item" }, { f: "qty" }, { f: "uom" }];
	}

	guess(t) {
		const size = { items: [100, 60], table: [100, 72], sign: [100, 60], line: [100, 14], gap: [50, 22], logo: [22, 60], qr: [15, 104], bar: [32, 50] }[t] || [50, 40];
		return { x: 0, y: 0, w: size[0], h: size[1] };
	}

	insert(t) {
		this.with_block(t, (block) =>
			this.arrange([block.id], (geo) => {
				const g = this.guess(t);
				const old = geo[this.sel];
				if (old) Object.assign(g, { x: g.w >= 100 ? 0 : old.x, y: old.y + old.h + 8, w: g.w >= 100 ? 100 : Math.min(g.w, 100 - old.x) });
				else g.y = Math.max(0, ...Object.values(geo).map((o) => o.y + o.h + 8));
				geo[block.id] = g;
				this.layout.blocks.push(block);
				this.sel = block.id;
				this.cells = this.caret = null;
			})
		);
	}

	// a table first asks how many rows and columns
	with_block(t, done) {
		const block = this.new_block(t);
		if (t !== "table") return done(block);
		this.table_dialog((data) => {
			block.id = this.new_block(t).id;
			done(Object.assign(block, data));
		});
	}

	table_dialog(done) {
		const d = new frappe.ui.Dialog({ title: __("Insert Table"), fields: [{ fieldtype: "HTML", fieldname: "box" }] });
		const box = d.fields_dict.box.$wrapper;
		const cells = Array.from({ length: 80 }, (_, i) => `<button data-n="${i}" aria-label="${Math.floor(i / 10) + 1} x ${(i % 10) + 1}"></button>`).join("");
		box.html(`<div class="gpst-grid">${cells}</div><p class="gpst-count">${__("Point at the size and click")}</p>
			<div class="gpst-own"><label>${__("Rows")}<input type="number" min="1" max="60" value="5" class="form-control" data-n-rows></label><label>${__("Columns")}<input type="number" min="1" max="20" value="4" class="form-control" data-n-cols></label><button class="btn btn-default btn-sm" data-own>${__("Insert Table")}</button></div>
			<button class="btn btn-default btn-sm" data-ready>${__("Ready invoice table with codes")}</button>`);
		const finish = (data) => (d.hide(), done(data));
		const size = (n) => [Math.floor(n / 10) + 1, (n % 10) + 1];
		box.on("mouseover focusin", ".gpst-grid [data-n]", (e) => {
			const [rows, cols] = size(+e.currentTarget.dataset.n);
			box.find(".gpst-grid [data-n]").each((i, el) => void el.classList.toggle("on", size(i)[0] <= rows && size(i)[1] <= cols));
			box.find(".gpst-count").text(__("{0} rows x {1} columns", [rows, cols]));
		});
		box.on("click", ".gpst-grid [data-n]", (e) => finish(GreenTable.make(...size(+e.currentTarget.dataset.n))));
		box.on("click", "[data-own]", () => {
			const value = (k, max) => Math.max(1, Math.min(max, parseInt(box.find(`[data-n-${k}]`).val()) || 1));
			finish(GreenTable.make(value("rows", 60), value("cols", 20)));
		});
		box.on("click", "[data-ready]", () => finish(GreenTable.invoice(this.line_kind(), this.layout.design === "mono" ? "#111111" : this.layout.color)));
		d.show();
	}

	line_kind() {
		const has = (f) => this.fields.columns.some((c) => c.f === f);
		return has("rate") && has("item_code") && !["Delivery Note", "Purchase Receipt", "Request for Quotation"].includes(this.doctype) ? "items" : has("item_code") ? "qty" : "ledger";
	}

	remove_block() {
		const id = this.sel;
		this.arrange([], (geo) => {
			const g = geo[id];
			delete geo[id];
			this.layout.blocks = this.layout.blocks.filter((b) => b.id !== id);
			this.sel = this.cells = null;
			// a row that is now empty closes; beside another block the place simply stays free
			const rest = Object.values(geo);
			if (rest.some((o) => o.y < g.y + g.h - 2.4 && o.y + o.h > g.y + 2.4)) return;
			const below = rest.filter((o) => o.y >= g.y + g.h - 2.4);
			const up = Math.min(...below.map((o) => o.y)) - g.y;
			below.forEach((o) => (o.y -= up));
		});
	}

	reset() {
		const args = { doctype: this.doctype, design: "compact", paper: this.layout.paper };
		this.call("get_sample", args).then((layout) => {
			if (!layout) return;
			this.replace(layout, __("Original design opened. Save keeps it, the back arrow brings yours back."));
		});
	}

	replace(layout, message) {
		this.close_editor();
		this.remember();
		this.sel = this.cells = this.lead = null;
		this.layout = layout;
		this.refresh();
		frappe.show_alert({ message, indicator: "blue" });
	}

	apply_sample(design) {
		const args = { doctype: this.doctype, design, paper: this.layout.paper, color: this.layout.color, lang: this.layout.lang };
		this.call("get_sample", args).then((layout) => {
			if (layout) this.replace(layout, __("Sample opened. The back arrow brings your layout back."));
		});
	}

	// ---- places ----------------------------------------------------------------------------
	// Every block has g = {x, w: % of the printable width, y, h: pixels}. Only the block that is moved changes; another
	// one gives way only where the two would lie on top of each other.
	is_free() {
		return !!(this.layout && this.layout.blocks.length && this.layout.blocks.every((b) => b.g));
	}

	is_picture(b) {
		return GREEN_PICTURES.includes(b.t);
	}

	measure(root) {
		root = root || this.shadow;
		const page = root.querySelector(".fw");
		if (!page) return null;
		const base = page.getBoundingClientRect();
		const z = base.width / page.offsetWidth || 1;
		const free = this.is_free();
		const out = {};
		root.querySelectorAll("[data-i]").forEach((el) => {
			const b = this.layout.blocks.find((x) => x.id === +el.dataset.i);
			if (!b) return;
			const r = ((free && el.closest(".box")) || el).getBoundingClientRect();
			const at = { l: r.left, r: r.right, t: r.top, b: r.bottom };
			// two boxes side by side are drawn equally high; each one keeps its own height in mind
			const box = free && el.closest("td.box");
			if (box) {
				const c = getComputedStyle(box);
				const extra = ["paddingTop", "paddingBottom", "borderTopWidth", "borderBottomWidth"].reduce((sum, k) => sum + parseFloat(c[k]), 0);
				at.b = at.t + el.getBoundingClientRect().height + extra * z;
			}
			const img = this.is_picture(b) && el.querySelector("img");
			const pad = !free || img ? this.pads(page, el.dataset.f, z) : null;
			if (img) {
				const i = img.getBoundingClientRect();
				at.l = i.left - (pad ? pad.l : 0);
				at.r = Math.max(i.right + (pad ? pad.r : 0), at.l + (b.t === "bar" ? 80 * z : 0));
			}
			if (!free) {
				if (!img) (at.l -= pad.l), (at.r += pad.r);
				at.t -= pad.t;
				at.b += pad.b;
			}
			at.l = Math.max(at.l, base.left);
			at.r = Math.min(at.r, base.right);
			at.t = Math.max(at.t, base.top);
			const g = { x: ((at.l - base.left) / base.width) * 100, y: (at.t - base.top) / z, w: ((at.r - at.l) / base.width) * 100, h: (at.b - at.t) / z };
			if (free && !img) (g.x = b.g.x), (g.w = b.g.w);
			// a table with narrow columns can not be smaller than its words
			if (!img && el.scrollWidth > el.clientWidth + 1) g.need = Math.min(100, g.w + ((el.scrollWidth - el.clientWidth + 1) / page.offsetWidth) * 100);
			out[b.id] = g;
		});
		return out;
	}

	pads(page, css, z) {
		const el = document.createElement("div");
		el.className = css || "";
		page.appendChild(el);
		const c = getComputedStyle(el);
		const sum = (s) => (parseFloat(c[`padding${s}`]) + parseFloat(c[`border${s}Width`])) * z;
		const out = { l: sum("Left"), r: sum("Right"), t: sum("Top"), b: sum("Bottom") };
		el.remove();
		return out;
	}

	geo() {
		if (!this.layout.blocks.length) return {};
		if (!this.pending) return this.measure();
		return this.is_free() ? Object.fromEntries(this.layout.blocks.map((b) => [b.id, { ...b.g }])) : null;
	}

	put(geo) {
		if (!geo) return;
		const round = (v) => Math.round(v * 1000) / 1000;
		this.layout.blocks.forEach((b) => {
			const g = geo[b.id];
			if (!g) return;
			const w = Math.max(1, Math.min(100, g.w));
			b.g = { x: round(Math.max(0, Math.min(g.x, 100 - w))), y: round(Math.max(0, g.y)), w: round(w), h: round(Math.max(0, g.h)) };
		});
		this.layout.blocks.sort((a, b) => (a.g && b.g ? (Math.abs(a.g.y - b.g.y) > 4 ? a.g.y - b.g.y : a.g.x - b.g.x) : 0));
	}

	// one change of places = one step back
	arrange(lead, fn) {
		this.close_editor();
		const geo = this.geo();
		if (!geo) return frappe.show_alert(__("One moment, the paper is still loading."));
		const before = JSON.stringify(this.layout);
		if (fn(geo) === false) return;
		this.undo.push(before);
		if (this.undo.length > 100) this.undo.shift();
		this.redo = [];
		this.put(geo);
		this.follow(lead);
		this.refresh();
	}

	follow(lead) {
		if (lead.length) this.lead = [...new Set([...(this.lead || []), ...lead])];
	}

	overlap(a, b) {
		return a.x < b.x + b.w - 0.5 && b.x < a.x + a.w - 0.5 && a.y < b.y + b.h - 2.4 && b.y < a.y + a.h - 2.4;
	}

	// makes room downwards; what was below stays below, and what is not in the way is not touched
	push(geo, lead) {
		const first = (id) => (lead.includes(id) ? 0 : 1);
		const order = Object.keys(geo).map(Number).sort((a, b) => (Math.abs(geo[a].y - geo[b].y) < 3 && first(a) !== first(b) ? first(a) - first(b) : geo[a].y - geo[b].y));
		const done = [];
		order.forEach((id) => {
			const g = geo[id];
			done.forEach((o) => {
				if (g.x < o.x + o.w - 0.5 && o.x < g.x + g.w - 0.5 && g.y < o.y + o.h - 2.4) g.y = o.y + o.h + 8;
			});
			done.push(g);
		});
	}

	// real heights are known only after drawing; true when the paper has to be drawn once more
	settle(seen, lead) {
		if (!seen) return false;
		const want = {};
		this.layout.blocks.forEach((b) => {
			const m = seen[b.id];
			const g = (want[b.id] = { ...b.g });
			if (!m) return;
			if (b.fh && m.h > g.h + 1.5) delete b.fh;
			g.h = m.h;
			if (m.need && lead.includes(b.id) && m.need > g.w + 0.2) {
				g.w = m.need;
				g.x = Math.max(0, Math.min(g.x, 100 - g.w));
				this.widened = true;
			}
			if (this.is_picture(b)) {
				const right = g.x + g.w > 99;
				g.w = m.w;
				if (right || g.x + g.w > 100) g.x = Math.max(0, 100 - g.w);
			}
		});
		this.push(want, lead);
		const again = Object.keys(want).some((id) => seen[id] && (Math.abs(want[id].y - seen[id].y) > 1.2 || Math.abs(want[id].x - seen[id].x) > 0.3 || want[id].w - seen[id].w > 0.3));
		this.put(want);
		return again;
	}

	// free space left and right of `slot`, between the blocks beside it
	room(geo, slot, skip) {
		let left = 0;
		let right = 100;
		const middle = slot.x + slot.w / 2;
		Object.entries(geo).forEach(([id, o]) => {
			if (skip.includes(+id) || o.y >= slot.y + slot.h - 2.4 || o.y + o.h <= slot.y + 2.4) return;
			if (o.x + o.w / 2 < middle) left = Math.max(left, o.x + o.w);
			else right = Math.min(right, o.x);
		});
		return right - left < 4 ? [slot.x, slot.x + slot.w] : [left, right];
	}

	swap(geo, a, b) {
		const [A, B] = [{ ...geo[a] }, { ...geo[b] }];
		const into = (slot, own, id) => {
			const [left, right] = this.room(geo, slot, [a, b]);
			const w = this.is_picture(this.layout.blocks.find((x) => x.id === id)) ? own.w : Math.min(own.w, right - left);
			const x = slot.x + slot.w / 2 > 50.5 ? slot.x + slot.w - w : slot.x;
			return { x: Math.max(left, Math.min(x, right - w)), y: slot.y, w, h: own.h };
		};
		geo[a] = into(B, A, a);
		geo[b] = into(A, B, b);
		// directly above each other: together they keep exactly the space they had
		const [up, low, UP, LOW] = A.y < B.y ? [a, b, A, B] : [b, a, B, A];
		const stacked = LOW.y >= UP.y + UP.h - 2.4 && UP.x < LOW.x + LOW.w - 0.5 && LOW.x < UP.x + UP.w - 0.5;
		const between = Object.entries(geo).some(([id, o]) => +id !== a && +id !== b && o.y >= UP.y + UP.h - 2.4 && o.y < LOW.y - 2.4 && o.x < UP.x + UP.w && UP.x < o.x + o.w);
		if (stacked && !between) geo[up].y = LOW.y + LOW.h - UP.h;
		return [low, up];
	}

	snap(value, list, reach) {
		const best = list.reduce((a, v) => (Math.abs(v - value) < Math.abs(a - value) ? v : a), Infinity);
		return Math.abs(best - value) <= reach ? best : value;
	}

	// where a block of the size `own` lands when it is let go at `p`
	landing(geo, own, off, p, id, picture) {
		const others = Object.entries(geo).filter(([k]) => +k !== id).map(([, o]) => o);
		const g = { x: p.x - off.x, y: p.y - off.y, w: own.w, h: own.h };
		const edges = [0, 50, 100, ...others.flatMap((o) => [o.x, o.x + o.w])];
		const x1 = this.snap(g.x, edges, 1.3);
		const x2 = this.snap(g.x + g.w, edges, 1.3);
		if (x1 !== g.x) g.x = x1;
		else if (x2 !== g.x + g.w) g.x = x2 - g.w;
		else if (Math.abs(g.x + g.w / 2 - 50) < 1.3) g.x = 50 - g.w / 2;
		g.y = this.snap(g.y, [0, ...others.flatMap((o) => [o.y, o.y + o.h + 8])], 6);
		let left = 0;
		let right = 100;
		others.forEach((o) => {
			if (p.y < o.y || p.y >= o.y + o.h) return;
			if (o.x >= p.x) right = Math.min(right, o.x);
			else left = Math.max(left, o.x + o.w);
		});
		if (!picture) g.w = Math.min(g.w, Math.max(6, right - left));
		g.x = Math.max(left, Math.min(g.x, right - g.w));
		if (g.x < 0) g.x = 0;
		const column = others.filter((o) => o.x < g.x + g.w - 0.5 && g.x < o.x + o.w - 0.5);
		const top = Math.max(0, ...column.filter((o) => o.y + o.h <= p.y + 0.01).map((o) => o.y + o.h));
		const end = Math.min(Infinity, ...column.filter((o) => o.y > p.y).map((o) => o.y));
		g.y = Math.max(top, Math.min(g.y, end - g.h));
		return g;
	}

	// ---- drag, drop and resize --------------------------------------------------------------
	point(e) {
		const page = this.shadow.querySelector(".fw");
		const base = page.getBoundingClientRect();
		return { x: ((e.clientX - base.left) / base.width) * 100, y: ((e.clientY - base.top) * page.offsetWidth) / base.width, width: page.offsetWidth };
	}

	bind_drag() {
		const block_of = (path) => path.find((n) => n.dataset && n.dataset.i);
		const cell_of = (path) => {
			const td = path.find((n) => n.dataset && n.dataset.r != null);
			return td ? { r: +td.dataset.r, c: +td.dataset.k, r2: +td.dataset.r, c2: +td.dataset.k } : null;
		};
		this.$(".gpst-pal").on("pointerdown", "[data-t]", (e) => {
			const o = e.originalEvent;
			if (o.pointerType === "mouse" && !o.button) this.drag = { kind: "new", t: e.currentTarget.dataset.t, x: o.clientX, y: o.clientY, pid: o.pointerId };
		});
		this.shadow.addEventListener("pointerdown", (e) => {
			const path = e.composedPath();
			if (this.editor) {
				if (path.includes(this.editor.box)) return;
				this.close_editor(true);
			}
			const el = block_of(path);
			const has = (css) => path.find((n) => n.classList && n.classList.contains(css));
			const tool = has("grip") || has("hz") || has("cl") || has("rl");
			if (!el || !(e.pointerType === "mouse" ? !e.button : tool)) return;
			e.preventDefault();
			$(document.activeElement).filter("input,textarea,select").trigger("blur");
			const d = { kind: "move", id: +el.dataset.i, x: e.clientX, y: e.clientY, pid: e.pointerId };
			if (has("hz")) Object.assign(d, { kind: "size", dir: has("hz").dataset.h });
			else if (has("cl")) Object.assign(d, { kind: "col", at: +has("cl").dataset.cl, line: has("cl") });
			else if (has("rl")) Object.assign(d, { kind: "row", at: +has("rl").dataset.rl, line: has("rl") });
			else if (!has("grip") && d.id === this.sel && cell_of(path)) {
				const cell = cell_of(path);
				d.kind = "cell";
				this.pick_cells(e.shiftKey && this.cells ? { ...this.cells, r2: cell.r, c2: cell.c } : cell);
			}
			this.drag = d;
		});
		this.shadow.addEventListener("click", (e) => {
			const path = e.composedPath();
			if (this.swallow || (this.editor && path.includes(this.editor.box))) return;
			if (path.some((n) => n.classList && (n.classList.contains("grip") || n.classList.contains("hz")))) return;
			const el = block_of(path);
			const id = el ? +el.dataset.i : null;
			if (id !== null && id === this.sel) {
				if (this.block().t !== "table") {
					const piece = path.find((n) => n.dataset && n.dataset.p);
					return this.pick_piece(piece ? piece.dataset.p : null);
				}
				if (e.pointerType !== "mouse" && cell_of(path)) this.pick_cells(cell_of(path));
				return;
			}
			this.select(id, el && cell_of(path));
		});
		this.shadow.addEventListener("dblclick", (e) => {
			const path = e.composedPath();
			const cell = cell_of(path);
			const b = this.block();
			if (!b || (this.editor && path.includes(this.editor.box))) return;
			if (b.t === "table") return cell && this.edit_cell(cell.r, cell.c);
			if (b.t === "logo") return this.$(".gpst-ins [data-a=image]").trigger("click");
			if (b.t === "qr" || b.t === "bar" || (b.t === "field" && !b.f)) return this.$(".gpst-ins [data-a=field]").trigger("click");
			const el = block_of(path);
			if (!el) return;
			// beside the words: the nearest ones
			const near = (n) => {
				const q = n.getBoundingClientRect();
				return Math.max(q.top - e.clientY, 0, e.clientY - q.bottom) * 4 + Math.max(q.left - e.clientX, 0, e.clientX - q.right);
			};
			const piece = path.find((n) => n.dataset && n.dataset.p) || [...el.querySelectorAll("[data-p]")].sort((x, y) => near(x) - near(y))[0];
			if (piece) this.edit_piece(piece.dataset.p, piece);
		});
		window.addEventListener("pointermove", (e) => this.drag_move(e));
		window.addEventListener("pointerup", (e) => this.drag_end(e));
		window.addEventListener("pointercancel", (e) => this.drag_end(e));
	}

	drag_move(e) {
		const d = this.drag;
		if (!d || e.pointerId !== d.pid) return;
		if (d.kind === "cell") {
			const td = this.shadow.elementsFromPoint(e.clientX, e.clientY).find((n) => n.dataset && n.dataset.r != null);
			if (td && this.cells && (+td.dataset.r !== this.cells.r2 || +td.dataset.k !== this.cells.c2)) this.pick_cells({ ...this.cells, r2: +td.dataset.r, c2: +td.dataset.k });
			return;
		}
		if (!d.on) {
			if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < (d.kind === "move" || d.kind === "new" ? 6 : 2)) return;
			d.geo = this.geo();
			if (!d.geo) return this.drag_stop();
			d.on = true;
			d.p = this.point({ clientX: d.x, clientY: d.y });
			const b = d.kind === "new" ? { t: d.t } : this.layout.blocks.find((x) => x.id === d.id);
			d.picture = this.is_picture(b);
			d.own = d.kind === "new" ? this.guess(d.t) : { ...d.geo[d.id] };
			d.off = d.kind === "new" ? { x: Math.min(d.own.w / 2, 8), y: 10 } : { x: Math.max(0, Math.min(d.own.w, d.p.x - d.own.x)), y: Math.max(0, Math.min(d.own.h, d.p.y - d.own.y)) };
			if (d.kind === "size" && d.picture) {
				const img = this.shadow.querySelector(`[data-i="${d.id}"] img`);
				d.px = img ? img.offsetHeight : 0;
			}
			if (d.kind === "new" || d.kind === "move") this.ghost.text(__(this.boot.blocks[b.t])).show();
		}
		this.ghost.css({ left: e.clientX + 14, top: e.clientY + 12 });
		d.plan = this.plan(d, e);
		this.show_plan(d);
	}

	plan(d, e) {
		const p = this.point(e);
		if (d.kind === "size") return this.size_plan(d, p.x - d.p.x, p.y - d.p.y, p.width);
		if (d.kind === "col") {
			const b = this.layout.blocks.find((x) => x.id === d.id);
			const [a, c] = [b.cw[d.at], b.cw[d.at + 1]];
			const by = Math.max(2 - a, Math.min(c - 2, ((p.x - d.p.x) / d.own.w) * 100));
			return { a: a + by, c: c - by };
		}
		if (d.kind === "row") {
			const tr = this.table_rows(this.shadow.querySelector(`[data-i="${d.id}"] .tb`))[d.at];
			return { h: Math.max(6, tr.offsetHeight + p.y - d.p.y), by: p.y - d.p.y };
		}
		const sheet = this.paper.getBoundingClientRect();
		if (e.clientX < sheet.left - 15 || e.clientX > sheet.right + 15 || e.clientY < sheet.top - 15 || e.clientY > sheet.bottom + 15) return null;
		const hit = Object.entries(d.geo).find(([id, o]) => +id !== d.id && p.x >= o.x && p.x < o.x + o.w && p.y >= o.y && p.y < o.y + o.h);
		if (hit && d.kind === "move") return { swap: +hit[0], g: hit[1] };
		if (hit) {
			const o = hit[1];
			return { g: { x: o.x, y: p.y > o.y + o.h / 2 ? o.y + o.h + 4 : o.y, w: d.picture ? d.own.w : Math.min(d.own.w, o.w), h: Math.min(d.own.h, 30) } };
		}
		return { g: this.landing(d.geo, d.own, d.off, { x: Math.max(0, Math.min(99.9, p.x)), y: Math.max(0, p.y) }, d.id, d.picture) };
	}

	size_plan(d, dx, dy, width) {
		const o = d.own;
		const dir = d.dir;
		const list = Object.entries(d.geo).filter(([id]) => +id !== d.id);
		const beside = list.filter(([, n]) => n.y < o.y + o.h - 2.4 && n.y + n.h > o.y + 2.4);
		const on_right = beside.filter(([, n]) => n.x >= o.x + o.w - 0.6);
		const on_left = beside.filter(([, n]) => n.x + n.w <= o.x + 0.6);
		const roof = Math.max(0, ...list.filter(([, n]) => n.y + n.h <= o.y + 2.4 && n.x < o.x + o.w - 0.5 && o.x < n.x + n.w - 0.5).map(([, n]) => n.y + n.h));
		const block = this.layout.blocks.find((b) => b.id === d.id);
		if (d.picture) {
			if (!d.px) return null;
			const from_right = dir.includes("w") || (o.x + o.w > 99 && !dir.includes("e"));
			const by = [];
			if (dir.includes("e")) by.push((o.w + dx) / o.w);
			if (dir.includes("w")) by.push((o.w - dx) / o.w);
			if (dir.includes("s")) by.push((o.h + dy) / o.h);
			if (dir.includes("n")) by.push((o.h - dy) / o.h);
			const space = from_right ? o.x + o.w - Math.max(0, ...on_left.map(([, n]) => n.x + n.w)) : Math.min(100, ...on_right.map(([, n]) => n.x)) - o.x;
			let k = Math.min(Math.max(...by), Math.max(1, space / o.w));
			const [low, high] = { qr: [40, 400], logo: [16, 400], bar: [14, 400] }[block.t];
			const px = Math.round(Math.max(low, Math.min(high, d.px * k)));
			k = px / d.px;
			const g = { w: Math.min(100, o.w * k), h: o.h * k };
			g.x = from_right ? o.x + o.w - g.w : o.x;
			g.y = dir.includes("n") ? Math.max(roof, o.y + o.h - g.h) : o.y;
			return { g, px, width };
		}
		const edges = [0, 50, 100, ...list.flatMap(([, n]) => [n.x, n.x + n.w])];
		const least = (id) => (this.is_picture(this.layout.blocks.find((b) => b.id === +id)) ? 1000 : 6);
		let [l, r, t, b] = [o.x, o.x + o.w, o.y, o.y + o.h];
		const beside_new = {};
		const narrow = Math.min(o.w, block.t === "sign" ? 30 : 3);
		if (dir.includes("e")) {
			r = Math.max(l + narrow, Math.min(100, this.snap(r + dx, edges, 1)));
			on_right.forEach(([id, n]) => (r = Math.min(r, Math.max(n.x, n.x + n.w - least(id)))));
			on_right.forEach(([id, n]) => r > n.x && (beside_new[id] = { ...n, x: r, w: n.x + n.w - r }));
		}
		if (dir.includes("w")) {
			l = Math.min(r - narrow, Math.max(0, this.snap(l + dx, edges, 1)));
			on_left.forEach(([id, n]) => (l = Math.max(l, Math.min(n.x + n.w, n.x + least(id)))));
			on_left.forEach(([id, n]) => l < n.x + n.w && (beside_new[id] = { ...n, w: l - n.x }));
		}
		if (dir.includes("s")) b = Math.max(t + 4, b + dy);
		if (dir.includes("n")) t = Math.min(b - 4, Math.max(roof, t + dy));
		return { g: { x: l, y: t, w: r - l, h: b - t }, beside: beside_new, width };
	}

	show_plan(d) {
		const page = this.shadow.querySelector(".fw");
		if (d.kind === "col") {
			const cols = this.shadow.querySelectorAll(`[data-i="${d.id}"] .tb col`);
			cols[d.at].style.setProperty("width", `${d.plan.a}%`, "important");
			cols[d.at + 1].style.setProperty("width", `${d.plan.c}%`, "important");
			const b = this.layout.blocks.find((x) => x.id === d.id);
			d.line.style.left = `${b.cw.slice(0, d.at).reduce((s, w) => s + w, 0) + d.plan.a}%`;
			return d.line.classList.add("on");
		}
		if (d.kind === "row") {
			d.line.style.transform = `translateY(${d.plan.by}px)`;
			return d.line.classList.add("on");
		}
		let land = page.querySelector(":scope > .land");
		if (!d.plan) return land && land.remove();
		if (!land) {
			land = document.createElement("div");
			page.appendChild(land);
		}
		const g = d.plan.g;
		land.className = `land ${d.plan.swap ? "swap" : ""}`;
		land.style.cssText = `left:${g.x}%;top:${g.y}px;width:${g.w}%;height:${Math.max(g.h, 6)}px`;
		const mm = (v) => Math.round(v * 0.26458);
		land.innerHTML = d.plan.swap ? `<b>⇄ ${__("Swap")}</b>` : d.kind === "size" ? `<b>${mm((g.w / 100) * d.plan.width)} × ${mm(g.h)} mm</b>` : "";
	}

	drag_stop() {
		this.drag = null;
		this.ghost.hide();
		this.shadow.querySelectorAll(".land").forEach((el) => el.remove());
	}

	drag_end(e) {
		const d = this.drag;
		if (!d || e.pointerId !== d.pid) return;
		this.drag_stop();
		if (d.kind === "cell") return this.inspector();
		if (!d.on) return;
		this.swallow = true;
		setTimeout(() => (this.swallow = false), 50);
		const plan = e.type === "pointerup" ? this.plan(d, e) : null;
		if (!plan) return this.mark();
		if (d.kind === "size") return this.resize(d.id, plan, d.dir);
		if (d.kind === "col" || d.kind === "row") {
			this.sel = d.id;
			return this.edit((b) => (d.kind === "col" ? ((b.cw[d.at] = plan.a), (b.cw[d.at + 1] = plan.c)) : (b.rows[d.at].h = Math.round(plan.h))));
		}
		if (d.kind === "new") {
			return this.with_block(d.t, (block) =>
				this.arrange([block.id], (geo) => {
					geo[block.id] = { ...plan.g };
					this.layout.blocks.push(block);
					this.sel = block.id;
					this.cells = this.caret = null;
				})
			);
		}
		if (d.id !== this.sel) this.cells = null;
		this.sel = d.id;
		if (plan.swap) return this.arrange([d.id, plan.swap], (geo) => void this.swap(geo, d.id, plan.swap));
		this.arrange([d.id], (geo) => void (geo[d.id] = { ...plan.g }));
	}

	resize(id, plan, dir) {
		if (id !== this.sel) this.cells = null;
		this.sel = id;
		const rows = this.block().t === "table" && this.shadow.querySelector(`[data-i="${id}"] .tb`);
		const seen = rows ? this.table_rows(rows).map((tr) => tr && tr.offsetHeight) : [];
		this.arrange([id, ...Object.keys(plan.beside || {}).map(Number)], (geo) => {
			const b = this.block();
			const by = plan.g.h / (geo[id].h || 1);
			Object.assign(geo, plan.beside || {});
			geo[id] = { ...plan.g };
			if (plan.px) {
				b[b.t === "logo" ? "h" : "px"] = plan.px;
				b.al = "";
			} else if (/[ns]/.test(dir)) {
				if (b.t === "table") b.rows.forEach((row, i) => (row.h = Math.max(6, Math.round((seen[i] || row.h) * by))));
				else if (b.t !== "gap") b.fh = 1;
			}
		});
	}

	// Up / Down: changes places with the next block above or below
	jump(by) {
		const id = this.sel;
		const geo = this.geo();
		if (!geo) return;
		const g = geo[id];
		const rows = Object.entries(geo).filter(([k, o]) => +k !== id && (by < 0 ? o.y < g.y - 2.4 : o.y > g.y + 2.4));
		const same = rows.filter(([, o]) => o.x < g.x + g.w - 0.5 && g.x < o.x + o.w - 0.5);
		const next = (same.length ? same : rows).sort(([, a], [, b]) => (by < 0 ? b.y - a.y : a.y - b.y))[0];
		if (next) this.arrange([id, +next[0]], (all) => void this.swap(all, id, +next[0]));
	}

	// closes the empty space between rows, everything else stays
	tidy() {
		this.arrange([], (geo) => {
			const list = Object.values(geo).sort((a, b) => a.y - b.y);
			let end = 0;
			let up = 0;
			list.forEach((g) => {
				if (g.y >= end - 2.4) up += Math.max(0, g.y - end - (end ? 10 : 0));
				end = Math.max(end, g.y + g.h);
				g.y -= up;
			});
		});
	}

	show_size() {
		const pane = this.$(".gpst-ins");
		if (!this.block() || this.pending) return;
		const g = (this.measure() || {})[this.sel];
		const page = this.shadow.querySelector(".fw");
		if (!g || !page) return;
		const set = (k, v) => pane.find(`[data-mm=${k}]`).not(":focus").val(Math.round(v * 0.26458));
		set("w", (g.w / 100) * page.offsetWidth);
		set("h", g.h);
		pane.find("[data-w=full]").toggleClass("on", g.w > 98.5);
		pane.find("[data-w=half]").toggleClass("on", Math.abs(g.w - 50) < 5);
	}

	// ---- table cells ------------------------------------------------------------------------
	pick_cells(s) {
		this.cells = s;
		this.caret = null;
		this.mark();
		if (!this.drag || this.drag.kind !== "cell") this.inspector();
	}

	style_cells(fn) {
		if (this.cells) this.edit((b) => GreenTable.cells(b, this.cells).forEach(fn));
	}

	cell() {
		const b = this.block();
		if (!b || b.t !== "table" || !this.cells) return null;
		const g = GreenTable.range(b, this.cells);
		return b.rows[g.r].c[g.c];
	}

	next_cell(by, write) {
		const b = this.block();
		const own = GreenTable.owners(b);
		const list = [];
		own.forEach((row, r) => row.forEach((o, c) => o[0] === r && o[1] === c && list.push([r, c])));
		const at = list.findIndex(([r, c]) => r === this.cells.r && c === this.cells.c) + by;
		if (at < 0 || at >= list.length) return;
		const [r, c] = list[at];
		this.pick_cells({ r, c, r2: r, c2: c });
		if (!write) return;
		if (this.pending) this.want_cell = [r, c];
		else this.edit_cell(r, c);
	}

	// writing directly in the cell
	edit_cell(r, c, typed) {
		const b = this.block();
		if (!b || b.t !== "table") return;
		this.close_editor(true);
		const td = this.shadow.querySelector(`[data-i="${b.id}"] td[data-r="${r}"][data-k="${c}"]`);
		if (!td) return;
		this.pick_cells({ r, c, r2: r, c2: c });
		this.open_editor(td, {
			value: b.rows[r].c[c].x || "",
			typed,
			commit: (text) => {
				const now = this.layout.blocks.find((x) => x.id === b.id);
				if (now && now.rows[r] && now.rows[r].c[c]) this.edit((t) => (t.rows[r].c[c].x = text));
			},
			next: (key, back) => {
				if (key === "Tab") this.next_cell(back ? -1 : 1, true);
				else if (r + 1 < b.rows.length) this.pick_cells({ r: r + 1, c, r2: r + 1, c2: c });
			},
			paste: (text) => this.edit((t) => GreenTable.paste(t, r, c, text)),
		});
	}

	// A small writing box exactly over `el`. commit(text) is called when something was changed.
	open_editor(el, o) {
		const page = this.shadow.querySelector(".fw");
		const base = page.getBoundingClientRect();
		const z = base.width / page.offsetWidth;
		const at = el.getBoundingClientRect();
		const look = getComputedStyle(el);
		const light = (look.color.match(/\d+/g) || [0, 0, 0]).slice(0, 3).reduce((a, v) => a + +v, 0) > 600;
		const box = document.createElement("textarea");
		box.className = "cell-edit";
		box.value = o.typed == null ? o.value : o.typed;
		const width = Math.min(Math.max(at.width / z + 26, 170), page.offsetWidth);
		box.style.cssText = `left:${Math.max(0, Math.min((at.left - base.left) / z - 3, page.offsetWidth - width))}px;top:${(at.top - base.top) / z - 3}px;width:${width}px;font-size:${Math.max(11, parseFloat(look.fontSize))}px;font-family:${look.fontFamily};font-weight:${look.fontWeight};color:${look.color};background:${light ? "#33413c" : "#fff"}`;
		page.appendChild(box);
		const least = Math.max(at.height / z + 6, 26);
		const grow = () => ((box.style.height = "0"), (box.style.height = `${Math.max(least, box.scrollHeight + 4)}px`));
		this.editor = { box, value: o.value, commit: o.commit };
		box.addEventListener("input", grow);
		box.addEventListener("keydown", (e) => {
			const ctrl = e.ctrlKey || e.metaKey;
			if (ctrl && e.key.toLowerCase() === "s") return;
			e.stopPropagation();
			if (e.key === "Escape") return this.close_editor();
			if (e.key === "Enter" && !ctrl && (e.altKey || e.shiftKey || o.lines)) {
				if (e.altKey) (e.preventDefault(), box.setRangeText("\n", box.selectionStart, box.selectionEnd, "end"), grow());
				return;
			}
			if (e.key !== "Enter" && e.key !== "Tab") return;
			e.preventDefault();
			this.close_editor(true);
			if (o.next) o.next(e.key, e.shiftKey);
		});
		box.addEventListener("paste", (e) => {
			e.stopPropagation();
			const text = e.clipboardData.getData("text/plain");
			if (!o.paste || !text.includes("\t")) return;
			e.preventDefault();
			this.close_editor();
			o.paste(text);
		});
		box.addEventListener("copy", (e) => e.stopPropagation());
		box.addEventListener("blur", () => this.editor && this.editor.box === box && this.close_editor(true));
		box.focus({ preventScroll: true });
		if (o.typed == null) box.select();
		grow();
	}

	close_editor(keep) {
		const e = this.editor;
		if (!e) return;
		this.editor = null;
		const text = e.box.value;
		e.box.remove();
		if (keep && text !== e.value) e.commit(text);
	}

	// ---- words inside a block ----------------------------------------------------------------
	// Every text of a block is a piece with a name. Own words and look are kept in b.tx[name]; the text and the heading of
	// a block have their own places (b.x, b.lbl).
	piece_key() {
		return this.piece && this.piece.id === this.sel ? this.piece.key : null;
	}

	piece_el(key) {
		return this.shadow.querySelector(`[data-i="${this.sel}"] [data-p="${key}"]`);
	}

	pick_piece(key) {
		this.piece = key ? { id: this.sel, key } : null;
		this.caret = null;
		this.mark();
		this.inspector();
		if (key) this.$(".gpst-ins").scrollTop(0);
	}

	edit_piece(key, el) {
		el = el || this.piece_el(key);
		if (!el || this.pending) return;
		this.close_editor(true);
		this.pick_piece(key);
		const id = this.sel;
		this.open_editor(el, {
			value: el.dataset.e,
			lines: key === "x" && this.block().t !== "title",
			commit: (text) => this.sel === id && this.set_piece(key, text, el.dataset.o),
		});
	}

	// `first` = the words the block writes by itself
	piece_text(b, key, text, first) {
		b.tx = b.tx || {};
		const own = (b.tx[key] = b.tx[key] || {});
		delete own.x;
		if (key === "x") b.x = text;
		else if (key === "lbl" && text) b.lbl = text;
		else if (text !== first) own.x = text;
		this.tidy_piece(b, key);
	}

	tidy_piece(b, key) {
		const own = b.tx && b.tx[key];
		if (!own) return;
		Object.keys(own).forEach((k) => k !== "x" && !own[k] && delete own[k]);
		if (!Object.keys(own).length) delete b.tx[key];
		if (!Object.keys(b.tx).length) delete b.tx;
	}

	set_piece(key, text, first) {
		const el = this.piece_el(key);
		const base = first == null ? el && el.dataset.o : first;
		this.edit((b) => this.piece_text(b, key, text, base));
	}

	// ---- font, size, color -------------------------------------------------------------------
	look_pane(scope, look, el) {
		const seen = el ? getComputedStyle(el) : {};
		const hex = (v, none) => {
			const m = (v || "").match(/[\d.]+/g);
			return m && !(m.length > 3 && +m[3] === 0) ? "#" + m.slice(0, 3).map((n) => (+n).toString(16).padStart(2, "0")).join("") : none;
		};
		const bold = look.bd ? look.bd === 1 : scope !== "cell" && +seen.fontWeight >= 600;
		const tick = (k, l, on) => `<button data-lt="${k}" class="${on ? "on" : ""}">${l}</button>`;
		const color = (k, l, now) => `<label>${l}<span class="gpst-pair"><input type="color" data-lk="${k}" value="${look[k] || now}"><button data-lx="${k}" title="${__("Automatic")}">×</button></span></label>`;
		return `<div class="gpst-look" data-scope="${scope}">
			<div class="gpst-two"><label>${__("Font")}<select data-lk="ff"><option value="">${__("Standard")}</option>${Object.entries(this.boot.fonts).map(([k, l]) => `<option value="${k}" ${look.ff === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
			<label>${__("Text size")}<input type="number" min="5" max="90" data-lk="sz" placeholder="${seen.fontSize ? Math.round(parseFloat(seen.fontSize)) : ""}" value="${look.sz || ""}"></label></div>
			<div class="gpst-seg">${tick("bd", "<b>B</b>", bold)}${tick("it", "<i>I</i>", look.it)}${tick("un", "<u>U</u>", look.un)}</div>
			<div class="gpst-two">${color("fg", __("Text color"), hex(seen.color, "#111111"))}${color("bg", __("Fill color"), "#ffffff")}</div></div>`;
	}

	bind_look(pane) {
		const change = (e, fn) => {
			const scope = e.currentTarget.closest("[data-scope]").dataset.scope;
			if (scope === "cell") return this.style_cells(fn);
			const key = this.piece_key();
			this.edit((b) => {
				if (scope === "piece") {
					b.tx = b.tx || {};
					fn((b.tx[key] = b.tx[key] || {}));
					this.tidy_piece(b, key);
				} else {
					fn((b.st = b.st || {}));
					Object.keys(b.st).forEach((k) => !b.st[k] && delete b.st[k]);
					if (!Object.keys(b.st).length) delete b.st;
				}
			});
		};
		pane.on("change", "[data-lk]", (e) => {
			const { value, dataset } = e.currentTarget;
			change(e, (o) => (o[dataset.lk] = dataset.lk === "sz" ? parseInt(value) || 0 : value));
		});
		pane.on("click", "[data-lx]", (e) => {
			e.preventDefault();
			const k = e.currentTarget.dataset.lx;
			change(e, (o) => delete o[k]);
		});
		pane.on("click", "[data-lt]", (e) => {
			const k = e.currentTarget.dataset.lt;
			const on = e.currentTarget.classList.contains("on");
			const cell = e.currentTarget.closest("[data-scope]").dataset.scope === "cell";
			if (k === "bd" && !cell) this.block().bd && delete this.block().bd;
			change(e, (o) => (o[k] = on ? (k === "bd" && !cell ? 2 : 0) : 1));
		});
	}

	piece_pane(b) {
		const key = this.piece_key();
		const el = key && this.piece_el(key);
		if (!el) return "";
		const own = (b.tx && b.tx[key]) || {};
		const mine = Object.keys(own).length || (key === "lbl" && b.lbl);
		return `<h5>${__("Selected Text")}</h5><textarea data-piece rows="${key === "x" ? 5 : 2}">${this.esc(el.dataset.e)}</textarea>
			<button data-a="insert_code">${__("Insert a Code")}</button>${this.look_pane("piece", own, el)}
			${mine ? `<button data-a="piece_auto">${__("Back to original")}</button>` : ""}`;
	}

	table_act(what) {
		const b = this.block();
		const g = GreenTable.range(b, this.cells);
		const rows = g.r2 - g.r + 1;
		const cols = g.c2 - g.c + 1;
		const stop = (text) => frappe.show_alert({ message: text, indicator: "orange" });
		const go = (cells, fn) => {
			if (cells) this.cells = cells;
			this.edit(fn);
		};
		const at = (r, c) => ({ r, c, r2: r, c2: c });
		if (what.startsWith("row_") && what !== "row_del" && b.rows.length >= 60) return stop(__("A table can have 60 rows."));
		if (what.startsWith("col_") && what !== "col_del" && b.cw.length >= 20) return stop(__("A table can have 20 columns."));
		const act = {
			row_above: () => go(at(g.r, g.c), (t) => GreenTable.add_row(t, g.r, g.r)),
			row_below: () => go(at(g.r2 + 1, g.c), (t) => GreenTable.add_row(t, g.r2 + 1, g.r2)),
			row_del: () => (rows >= b.rows.length ? stop(__("At least one is needed.")) : go(at(Math.max(0, g.r - 1), g.c), (t) => GreenTable.drop_rows(t, g.r, g.r2))),
			col_left: () => go(at(g.r, g.c), (t) => GreenTable.add_col(t, g.c, g.c)),
			col_right: () => go(at(g.r, g.c2 + 1), (t) => GreenTable.add_col(t, g.c2 + 1, g.c2)),
			col_del: () => (cols >= b.cw.length ? stop(__("At least one is needed.")) : go(at(g.r, Math.max(0, g.c - 1)), (t) => GreenTable.drop_cols(t, g.c, g.c2))),
			merge: () => {
				if (rows === 1 && cols === 1) return stop(__("Select two or more cells first: hold the mouse and pull over them."));
				const kind = (r) => (r.each ? {} : r.hd ? 1 : 0);
				const list = b.rows.slice(g.r, g.r2 + 1).map(kind);
				if (list.some((k) => k !== list[0])) return stop(__("Heading, repeating and normal rows can not be merged with each other."));
				go(at(g.r, g.c), (t) => GreenTable.merge(t, g));
			},
			split: () => go(null, (t) => GreenTable.split(t, g)),
			img_up: () => this.upload((url) => this.style_cells((c) => Object.assign(c, { img: url, ih: c.ih || 40 }))),
			img_logo: () => this.style_cells((c) => Object.assign(c, { img: "logo", ih: c.ih || 40 })),
			img_qr: () => this.style_cells((c) => Object.assign(c, { img: "qr", ih: c.ih || 90 })),
			img_item: () => this.style_cells((c) => Object.assign(c, { img: "item", ih: c.ih || 34 })),
			img_no: () => this.style_cells((c) => (delete c.img, delete c.ih)),
			lines_all: () => go(null, (t) => GreenTable.border(t, g, "all", true)),
			lines_no: () => go(null, (t) => GreenTable.border(t, g, "all", false)),
		};
		act[what]();
	}

	upload(done) {
		new frappe.ui.FileUploader({
			allow_multiple: false,
			make_attachments_public: true,
			restrictions: { allowed_file_types: ["image/*"] },
			on_success: (file) => {
				if (!file.file_url.startsWith("/files/")) return frappe.msgprint(__("Please upload the image as a public file."));
				done(file.file_url);
			},
		});
	}

	table_pane(b) {
		const cell = this.cell();
		const table = `<h5>${__("Whole Table")}</h5><div class="gpst-two"><label>${__("Line thickness")}<input type="number" min="0" max="6" step="0.5" data-tb="bw" value="${b.bw}"></label><label>${__("Cell space")}<input type="number" min="0" max="40" data-tb="pad" value="${b.pad}"></label></div>
			<label>${__("Line color")}</label><div class="gpst-two"><input type="color" data-tb="bc" value="${b.bc && b.bc !== "transparent" ? b.bc : this.layout.color}" aria-label="${__("Line color")}"><button data-tw="clear" class="${b.bc === "transparent" ? "on" : ""}">${__("Transparent")}</button></div>
			<button data-tw="even">${__("Equal columns")}</button>`;
		if (!cell) return `<p>${__("Click a cell to change it. Double-click to write in it. Pull over several cells to select them.")}</p>${table}`;
		const g = GreenTable.range(b, this.cells);
		const row = b.rows[g.r];
		const one = GreenTable.cells(b, this.cells).length === 1;
		const seg = (k, list) => `<div class="gpst-seg">${list.map(([v, l, t]) => `<button data-cp="${k}" data-v="${v}" title="${t || l}" class="${(cell[k] || "") === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
		const act = (...list) => `<div class="gpst-seg">${list.map(([k, l]) => `<button data-x="${k}">${l}</button>`).join("")}</div>`;
		const side = (k, l) => `<button data-side="${k}" class="${(cell.nb || "").includes(k) ? "" : "on"}">${l}</button>`;
		return `<h5>${one ? __("Cell {0}", [String.fromCharCode(65 + g.c) + (g.r + 1)]) : __("{0} rows x {1} columns", [g.r2 - g.r + 1, g.c2 - g.c + 1])}</h5>
			${one ? `<textarea data-cell rows="3" placeholder="${__("Text or codes")}">${this.esc(cell.x)}</textarea><button data-a="insert_code">${__("Insert a Code")}</button>` : ""}
			${seg("al", [["", __("Left")], ["center", __("Center")], ["right", __("Right")]])}
			${seg("va", [["", __("Top")], ["middle", __("Middle")], ["bottom", __("Bottom")]])}
			${this.look_pane("cell", cell, this.shadow.querySelector(`[data-i="${b.id}"] td[data-r="${g.r}"][data-k="${g.c}"]`))}
			<label>${__("Image in cell")}</label>${act(["img_up", __("Upload")], ["img_logo", __("Logo")])}${act(["img_qr", "QR"], ...(row.each ? [["img_item", __("Item image")]] : []), ...(cell.img ? [["img_no", __("Remove")]] : []))}
			${cell.img ? `<label>${__("Image height")}<input type="range" min="8" max="300" data-ih value="${cell.ih || 40}"></label>` : ""}
			<label>${__("Lines")}</label><div class="gpst-seg">${side("t", "⊤")}${side("b", "⊥")}${side("l", "⊢")}${side("r", "⊣")}</div>${act(["lines_all", __("All")], ["lines_no", __("None")])}
			<label>${__("Cells")}</label>${act(["merge", __("Merge")], ["split", __("Split")])}
			<label>${__("Row")}</label>${act(["row_above", __("+ Above")], ["row_below", __("+ Below")], ["row_del", __("Delete")])}
			<label class="ck"><input type="checkbox" data-rk="each" ${row.each ? "checked" : ""}>${__("Repeat for every item")}</label><label class="ck"><input type="checkbox" data-rk="hd" ${row.hd ? "checked" : ""}>${__("Heading on every page")}</label>
			<label>${__("Column")}</label>${act(["col_left", __("+ Left")], ["col_right", __("+ Right")], ["col_del", __("Delete")])}
			<div class="gpst-two"><label>${__("Row height (mm)")}<input type="number" min="2" step="1" data-rh value="${Math.round(row.h * 0.26458)}"></label><label>${__("Column width (%)")}<input type="number" min="2" max="95" step="1" data-cwid value="${Math.round(b.cw[g.c])}"></label></div>
			${table}`;
	}

	bind_table_pane(pane) {
		pane.on("click", "[data-x]", (e) => this.table_act(e.currentTarget.dataset.x));
		pane.on("click", "[data-tw]", (e) => {
			const even = e.currentTarget.dataset.tw === "even";
			this.edit((b) => (even ? (b.cw = b.cw.map(() => 100 / b.cw.length)) : (b.bc = b.bc === "transparent" ? "" : "transparent")));
		});
		pane.on("click", "[data-cp]", (e) => {
			const d = e.currentTarget.dataset;
			this.style_cells((c) => (c[d.cp] = d.v));
		});
		pane.on("click", "[data-side]", (e) => {
			const k = e.currentTarget.dataset.side;
			const on = !e.currentTarget.classList.contains("on");
			this.edit((b) => GreenTable.border(b, this.cells, k, on));
		});
		pane.on("change", "[data-ih]", (e) => this.style_cells((c) => c.img && (c.ih = +e.target.value)));
		pane.on("change", "[data-tb]", (e) => this.edit((b) => (b[e.target.dataset.tb] = e.target.type === "color" ? e.target.value : +e.target.value || 0)));
		pane.on("change", "[data-rh]", (e) => {
			const g = GreenTable.range(this.block(), this.cells);
			this.edit((b) => b.rows.slice(g.r, g.r2 + 1).forEach((r) => (r.h = Math.max(6, (+e.target.value || 6) / 0.26458))));
		});
		pane.on("change", "[data-cwid]", (e) => {
			const g = GreenTable.range(this.block(), this.cells);
			this.edit((b) => {
				if (b.cw.length < 2) return;
				const w = Math.max(2, Math.min(100 - 2 * (b.cw.length - 1), +e.target.value || 2));
				const rest = 100 - b.cw[g.c];
				b.cw = b.cw.map((o, i) => (i === g.c ? w : (o * (100 - w)) / rest));
			});
		});
		pane.on("change", "[data-rk]", (e) => {
			const k = e.target.dataset.rk;
			const g = GreenTable.range(this.block(), this.cells);
			if (k === "hd" && e.target.checked && this.block().rows.slice(0, g.r).some((r) => !r.hd)) {
				e.target.checked = false;
				return frappe.show_alert({ message: __("Heading rows are the first rows of the table."), indicator: "orange" });
			}
			this.edit((b) =>
				b.rows.forEach((r, i) => {
					if (k === "hd" && !e.target.checked && i >= g.r) delete r.hd;
					if (i < g.r || i > g.r2) return;
					delete r.each;
					delete r.hd;
					if (e.target.checked) r[k] = 1;
				})
			);
		});
	}

	// ---- inspector -------------------------------------------------------------------------
	inspector() {
		const b = this.block();
		const seg = (key, now, list) =>
			`<div class="gpst-seg">${list.map(([v, l]) => `<button data-p="${key}" data-v="${v}" class="${(now || "") === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
		let html = "";
		if (!b) {
			html = `<h5>${__("Settings")}</h5><p>${__("Click a block on the paper to change it. Drag it onto another block to swap the two, or onto a free place.")}</p><button data-a="tidy">${__("Remove Empty Gaps")}</button>`;
		} else {
			html = `<h5>${this.esc(__(this.boot.blocks[b.t]))}</h5>`;
			const piece = this.piece_pane(b);
			html += piece;
			if (!piece && this.shadow.querySelector(`[data-i="${b.id}"] [data-p]`)) html += `<p>${__("Double-click a text on the paper to write in it. One click chooses it for font, size and color.")}</p>`;
			if (!piece && ["title", "text", "terms"].includes(b.t)) {
				html += `<label>${__("Text")}</label><textarea data-i="x" rows="${b.t === "title" ? 2 : 5}" placeholder="${b.t === "title" ? __("Automatic title") : b.t === "terms" ? __("Terms of the voucher") : ""}">${this.esc(b.x)}</textarea>
					<button data-a="insert_code">${__("Insert a Code")}</button>`;
			}
			if (b.t === "table") html += this.table_pane(b);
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
			const picture = this.is_picture(b);
			if (!["qr", "logo", "bar", "line", "gap"].includes(b.t)) {
				html += `<h5>${__("Whole Block")}</h5>${this.look_pane("block", Object.assign({}, b.bd ? { bd: 1 } : {}, b.st), this.shadow.querySelector(`[data-i="${b.id}"]`))}`;
			}
			html += `<div class="gpst-two"><label>${__("Width (mm)")}<input type="number" min="5" data-mm="w"></label><label>${__("Height (mm)")}<input type="number" min="2" data-mm="h"></label></div>
				${b.fh ? `<button data-a="auto_height">${__("Automatic height")}</button>` : ""}
				${picture ? "" : `<div class="gpst-seg"><button data-w="full">${__("Full")}</button><button data-w="half">${__("Half")}</button></div>`}
				${b.t === "table" ? "" : `<label>${__("Position")}</label>${seg("al", picture && b.g && !b.al ? "own" : b.al, [["", __("Left")], ["center", __("Center")], ["right", __("Right")]])}
				<label>${__("Size")}</label>${seg("sz", b.sz, [["s", __("Small")], ["", __("Normal")], ["l", __("Large")]])}`}
				<div class="gpst-seg"><button data-m="-1">${__("Up")}</button><button data-m="1">${__("Down")}</button></div>
				<div class="gpst-seg"><button data-m="copy">${__("Copy")}</button><button data-m="del" class="del">${__("Remove")}</button></div>`;
		}
		html += `<h5 style="margin-top:14px">${__("Color")}</h5><div class="gpst-colors">${this.colors
			.map((c) => `<button data-c="${c}" style="background:${c}" class="${this.layout.color === c ? "on" : ""}" aria-label="${c}"></button>`)
			.join("")}<input type="color" data-pick value="${this.layout.color}" aria-label="${__("Own color")}"></div>`;
		this.$(".gpst-ins").html(html);
		this.show_size();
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
			image: () => this.upload((url) => this.edit((b) => (b.url = url))),
			tidy: () => this.tidy(),
			piece_auto: () => {
				const key = this.piece_key();
				this.edit((b) => {
					if (b.tx) delete b.tx[key];
					if (key === "lbl") b.lbl = "";
				});
			},
			auto_height: () => this.edit((b) => delete b.fh),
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
		this.bind_table_pane(pane);
		this.bind_look(pane);
		pane.on("click", "[data-p]", (e) => {
			const { p, v } = e.currentTarget.dataset;
			if (p === "al" && this.is_picture(this.block())) return this.place_picture(v);
			this.edit((b) => {
				b[p] = v;
				if (p === "sz") delete b.px;
			});
		});
		pane.on("click", "[data-w]", (e) => {
			const full = e.currentTarget.dataset.w === "full";
			this.arrange([this.sel], (geo) => {
				const g = geo[this.sel];
				geo[this.sel] = { ...g, w: full ? 100 : 50, x: full ? 0 : g.x + g.w / 2 > 50.5 ? 50 : 0 };
			});
		});
		pane.on("change", "[data-mm]", (e) => {
			const geo = this.geo();
			const width = this.shadow.querySelector(".fw").offsetWidth;
			const px = Math.max(1, +e.target.value || 0) / 0.26458;
			const own = geo && geo[this.sel];
			if (!own) return;
			const wide = e.target.dataset.mm === "w";
			const img = this.is_picture(this.block()) && this.shadow.querySelector(`[data-i="${this.sel}"] img`);
			const dir = !wide ? "s" : own.x + own.w > 99 && own.x > 1 ? "w" : "e";
			const by = wide ? (px / width) * 100 - own.w : px - own.h;
			const plan = this.size_plan({ id: this.sel, own, geo, dir, picture: this.is_picture(this.block()), px: img ? img.offsetHeight : 0 }, dir === "w" ? -by : by, by, width);
			if (plan) this.resize(this.sel, plan, dir);
		});
		pane.on("click", "[data-c]", (e) => this.change((l) => (l.color = e.currentTarget.dataset.c)));
		pane.on("change", "[data-pick]", (e) => this.change((l) => (l.color = e.target.value)));
		pane.on("change", "[data-flag]", (e) => this.edit((b) => (b.show[e.target.dataset.flag] = e.target.checked ? 1 : 0)));
		pane.on("focusin", "textarea,input[type=text],input[type=range]", () => (this.typing = false));
		pane.on("input", "[data-piece]", (e) => {
			const key = this.piece_key();
			const el = key && this.piece_el(key);
			if (!el) return;
			if (!this.typing) {
				this.remember();
				this.first = el.dataset.o;
			}
			this.typing = true;
			this.piece_text(this.block(), key, e.target.value, this.first);
			this.follow([this.sel]);
			this.refresh({ keep_inspector: true, wait: 350 });
		});
		pane.on("input", "[data-cell]", (e) => {
			if (!this.cell()) return;
			if (!this.typing) this.remember();
			this.typing = true;
			this.cell().x = e.target.value;
			this.follow([this.sel]);
			this.refresh({ keep_inspector: true, wait: 350 });
		});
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
			this.follow([this.sel]);
			this.refresh({ keep_inspector: true, wait: 350 });
		});
		pane.on("focusout", "textarea[data-i=x],textarea[data-cell],textarea[data-piece]", (e) => (this.caret = e.target.selectionEnd));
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
			if (what === "del") return this.remove_block();
			if (what !== "copy") return this.jump(+what);
			this.arrange([this.layout.blocks.length ? Math.max(...this.layout.blocks.map((b) => b.id)) + 1 : 1], (geo) => {
				const copy = JSON.parse(JSON.stringify(this.block()));
				const g = geo[this.sel];
				copy.id = Math.max(...this.layout.blocks.map((b) => b.id)) + 1;
				this.layout.blocks.push(copy);
				geo[copy.id] = { ...g, y: g.y + g.h + 8 };
				this.sel = copy.id;
			});
		});
	}

	place_picture(side) {
		this.arrange([this.sel], (geo) => {
			const g = geo[this.sel];
			const [left, right] = this.room(geo, g, [this.sel]);
			g.x = side === "right" ? right - g.w : side === "center" ? Math.max(left, Math.min(50 - g.w / 2, right - g.w)) : left;
			this.block().al = side;
		});
	}

	edit(fn) {
		if (!this.block()) return;
		this.follow([this.sel]);
		this.change(() => fn(this.block()));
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
			// {{ item... }} has a meaning only in a row that repeats for every item
			const b = this.block();
			const each = b && (b.t === "table" ? this.cells && b.rows[GreenTable.range(b, this.cells).r].each : b.t === "items" && /^c_/.test(this.piece_key() || ""));
			const groups = each ? [...r.groups.filter((g) => g.line || g.main), ...r.groups.filter((g) => !g.line && !g.main)] : r.groups.filter((g) => !g.line && !g.main);
			const list = groups.flatMap((g) => g.rows.map((x) => ({ l: `${x.label} (${g.title})`, f: x.code })));
			this.pick(__("Insert a Code"), list, (x) => done(x.f));
		});
	}

	type_code(code) {
		const cell = this.cell();
		const box = this.$(".gpst-ins textarea[data-i=x],.gpst-ins textarea[data-cell],.gpst-ins textarea[data-piece]")[0];
		if (!box) return;
		const at = this.caret == null ? box.value.length : Math.min(this.caret, box.value.length);
		const text = box.value.slice(0, at) + code + box.value.slice(at);
		const key = this.piece_key();
		if (key) this.set_piece(key, text);
		else this.edit((b) => (cell ? (this.cell().x = text) : (b.x = text)));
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
	// the last change must be on the paper before it is stored
	when_ready(fn) {
		this.close_editor(true);
		if (!this.pending) return fn();
		return new Promise((done) => setTimeout(() => done(this.when_ready(fn)), 80));
	}

	keep(info, stored) {
		this.info = info;
		this.saved = stored;
		this.set_dirty(JSON.stringify(this.layout) !== stored);
	}

	save() {
		return this.when_ready(() => {
			if (!this.name) return this.create();
			const text = JSON.stringify(this.layout);
			return this.call("save_draft", { name: this.name, layout: text }, true).then((info) => {
				if (!info) return;
				this.keep(info, text);
				frappe.show_alert({ message: __("Saved. Prints change when you publish."), indicator: "green" });
				return this.reload_rows();
			});
		});
	}

	publish() {
		return this.when_ready(() => this.publish_now());
	}

	publish_now() {
		if (!this.name) return this.create();
		const text = JSON.stringify(this.layout);
		const go = () =>
			this.call("publish", { name: this.name, layout: text }, true).then((info) => {
				if (!info) return;
				this.keep(info, text);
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
			title: copy ? __("Save As") : __("New Layout"),
			fields: [
				{ fieldtype: "Data", fieldname: "title", label: __("Name"), reqd: 1, default: copy && this.name ? `${this.name} 2` : "", description: __("This name appears in the Print screen") },
				{ fieldtype: "Link", fieldname: "company", label: __("Only for Company"), options: "Company", description: __("Optional. Vouchers of this company then use it automatically in place of the general layout.") },
				{ fieldtype: "Check", fieldname: "publish", label: __("Show it in the Print screen now"), default: 1 },
				...(copy && this.name ? [{ fieldtype: "HTML", options: `<p class="text-muted">${__("{0} stays exactly as it was last saved. The new one also stays in ERPNext when the app is removed.", [`<b>${this.esc(this.name)}</b>`])}</p>` }] : []),
			],
			primary_action_label: copy ? __("Save As") : __("Create"),
			primary_action: async (v) => {
				const layout = copy || !this.name ? this.layout : await this.call("get_sample", { doctype: this.doctype });
				if (!layout) return;
				const text = JSON.stringify(layout);
				let info = await this.call("create", { doctype: this.doctype, title: v.title, company: v.company, layout: text }, true);
				if (!info) return; // the name is taken: the dialog stays open
				d.hide();
				if (v.publish) info = (await this.call("publish", { name: info.name, layout: text }, true)) || info;
				this.rows = (await this.call("get_layouts", { doctype: this.doctype })) || this.rows;
				this.use(info);
				frappe.show_alert({ message: __("Saved as {0}.", [this.esc(info.name)]), indicator: "green" }, 6);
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
			.html(`<div class="gpst-pick">${list.map((h, i) => `<button data-n="${i}"><span>${frappe.datetime.str_to_user(h.on)}</span><small>${this.esc(h.by)}</small></button>`).join("")}</div><p class="text-muted" style="margin-top:8px">${__("It only opens on the screen. Publish it to use it again.")}</p>`)
			.on("click", "[data-n]", (e) => {
				d.hide();
				this.call("get_version", { name: this.name, index: e.currentTarget.dataset.n }).then((layout) => layout && this.replace(layout, __("Older version opened. The back arrow brings yours back.")));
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
		this.when_ready(() => open_url_post("/api/method/green_print_studio.studio.test_pdf", { doctype: this.doctype, layout: JSON.stringify(this.layout), docname: this.docname || "" }, true));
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
