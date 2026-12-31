from frappe import __version__ as _version

from green_print_studio import __version__ as _app_version

app_name = "green_print_studio"
app_title = "Green Print Studio"
app_publisher = "Green Digitize"
app_description = "Drag and drop print designer for ERPNext: ready designs, VAT, QR, Arabic and Urdu"
app_email = "greendigitize@gmail.com"
app_license = "mit"
app_logo_url = "/assets/green_print_studio/images/green_print_studio.svg"
required_apps = ["erpnext"]

# v15 sends every "/app/<page>" of this hook to a workspace unless the first part names one ("home").
# The browser turns "/app/home/../green-print-studio" into "/app/green-print-studio".
_v16 = int(_version.split(".")[0]) >= 16
app_home = "/desk/green-print-studio" if _v16 else "/app/home/../green-print-studio"

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "green_print_studio.studio.has_app_permission",
	}
]

after_install = "green_print_studio.install.after_install"
after_migrate = "green_print_studio.install.after_migrate"
before_uninstall = "green_print_studio.install.before_uninstall"

# "Open in Studio" in ERPNext's own Print screen
page_js = {"print": "public/js/print_screen.js"}

# drops the browser's old copy of the Studio after an update
app_include_js = [f"/assets/green_print_studio/js/desk.js?v={_app_version}"]

if not _v16:
	# "Print Studio" in the left list. v16 shows the app on its Desktop by itself.
	app_include_icons = ["green_print_studio/icons/green_print_studio_icons.svg"]
	app_include_js.append(f"/assets/green_print_studio/js/sidebar_v15.js?v={_app_version}")

jinja = {
	"methods": [
		"green_print_studio.jinja.green_print",
		"green_print_studio.jinja.green_value",
	],
}
