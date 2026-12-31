// The desk keeps every page's script in the browser for two days, so an update of the app would not be seen.
// This small file is loaded fresh on every version and drops the old copies.
(function () {
	try {
		const version = new URL(document.currentScript.src).searchParams.get("v");
		if (localStorage.getItem("green_print_studio_version") === version) return;
		["green-print-studio", "print"].forEach((page) => localStorage.removeItem(`_page:${page}`));
		localStorage.setItem("green_print_studio_version", version);
	} catch (e) {
		console.warn(e);
	}
})();
