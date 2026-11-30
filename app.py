import streamlit as st
from streamlit_paste_button import paste_image_button
import os
import io
import csv
import json
import re
import smtplib
from datetime import datetime
from PIL import Image
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage

# --- PAGE CONFIG ---
try:
    logo_img = Image.open("logo.png")
except Exception:
    logo_img = "🚛"

st.set_page_config(
    page_title="Waconia Transport Inc. - Dispatch Portal",
    page_icon=logo_img,
    layout="wide"
)
# --- CSS STYLING ---
st.markdown("""
    <style>
        .stMarkdown h1, .stMarkdown h2, .stMarkdown h3 {
            color: #333333;
        }
        .stMarkdown p, .stMarkdown li {
            font-size: 14px;
            color: #333333;
        }
        div[data-testid="stExpander"] {
            border: 1px solid #e0e0e0 !important;
            border-radius: 8px !important;
            box-shadow: 0 2px 5px rgba(0,0,0,0.05) !important;
        }
        button[data-testid="stExpanderHeader"] {
            background-color: #f8f9fa !important;
            color: #333333 !important;
            font-weight: 600 !important;
        }
    </style>
""", unsafe_allow_html=True)

# --- PERSISTENT FILE PATHS ---
DRIVERS_FILE = "drivers_config.json"

# --- SMTP TEST HELPER ---
def test_smtp_connection(sender_email, raw_password, smtp_server="smtp.gmail.com", smtp_port=587):
    clean_sender = (sender_email or "").strip()
    app_password = (raw_password or "").replace(" ", "").strip()
    if not clean_sender:
        return False, "Sender Email is empty."
    if not app_password:
        return False, "Gmail App Password is empty."
    try:
        port = int(smtp_port)
        if port == 465:
            server = smtplib.SMTP_SSL(smtp_server, 465, timeout=12)
            server.login(clean_sender, app_password)
            server.quit()
        else:
            server = smtplib.SMTP(smtp_server, port, timeout=12)
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(clean_sender, app_password)
            server.quit()
        return True, f"SMTP login succeeded ({smtp_server}:{port}) for {clean_sender}!"
    except smtplib.SMTPAuthenticationError:
        return False, "Authentication failed. Check your 16-character Gmail App Password and 2-Step Verification."
    except Exception as e:
        return False, f"SMTP connection error: {str(e)}"

# --- EMAIL CONFIG SIDEBAR INPUT ---
st.sidebar.header("📧 Email Configuration")
SENDER_EMAIL = st.sidebar.text_input("Sender Email", value="waconiadispatch@gmail.com")
SENDER_PASSWORD = st.sidebar.text_input("Gmail App Password", type="password", value=os.getenv("SENDER_PASSWORD", ""))
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

if st.sidebar.button("🔌 Test SMTP Connection"):
    ok, diag_msg = test_smtp_connection(SENDER_EMAIL, SENDER_PASSWORD, SMTP_SERVER, SMTP_PORT)
    if ok:
        st.sidebar.success(diag_msg)
    else:
        st.sidebar.error(diag_msg)

st.sidebar.markdown("---")

# --- STORAGE HELPERS ---
def load_json_file(filepath, default_data):
    if os.path.exists(filepath):
        try:
            with open(filepath, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return default_data

def save_json_file(filepath, data):
    try:
        with open(filepath, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        st.sidebar.error(f"Error saving data: {e}")

# --- DEFAULT DRIVERS ---
DEFAULT_DRIVERS = [
    {"name": "Steve Smith", "email": "ssmontana26@gmail.com", "phone": "(651) 366-7027", "available": True, "home_city": "Harris, MN", "mn_only": True},
    {"name": "Troy Spiczka", "email": "tspiczka@centurylink.net", "phone": "(320) 267-9104", "available": True, "home_city": "St. Augusta, MN", "mn_only": False},
    {"name": "Bill Daugherty", "email": "williamdaugherty19@gmail.com", "phone": "(612) 924-5540", "available": True, "home_city": "Cambridge, MN", "mn_only": True},
    {"name": "Rafael Barragan", "email": "rafjr2@gmail.com", "phone": "(320) 979-4864", "available": True, "home_city": "Atwater, MN", "mn_only": False},
    {"name": "Tyler Kinney", "email": "tkinney789@gmail.com", "phone": "(763) 280-0376", "available": True, "home_city": "St. Cloud, MN", "mn_only": False},
    {"name": "Daryn Schwartz", "email": "emeraldranchfarm@gmail.com", "phone": "(715) 977-0152", "available": True, "home_city": "Emerald, WI", "mn_only": False},
    {"name": "Sam Markham", "email": "markhamsj28@gmail.com", "phone": "(320) 552-3232", "available": True, "home_city": "Brownton, MN", "mn_only": False},
    {"name": "James McCormick", "email": "mcjim7773@msn.com", "phone": "(612) 554-3877", "available": True, "home_city": "Waverly, MN", "mn_only": False},
    {"name": "Tyler Mertens", "email": "tmertens34@gmail.com", "phone": "(715) 559-0382", "available": True, "home_city": "Baldwin, WI", "mn_only": False},
    {"name": "Nicholis Young", "email": "nicholasyoung76@yahoo.com", "phone": "(302) 244-8010", "available": True, "home_city": "Alexandria, MN", "mn_only": False},
]

# --- SESSION STATE INITIALIZATION ---
if "drivers" not in st.session_state:
    loaded_drivers = load_json_file(DRIVERS_FILE, DEFAULT_DRIVERS)
    for d in loaded_drivers:
        if "mn_only" not in d:
            d["mn_only"] = False
    st.session_state["drivers"] = loaded_drivers

if "fetched_loads" not in st.session_state:
    st.session_state["fetched_loads"] = []

if "load_assignments" not in st.session_state:
    st.session_state["load_assignments"] = {}

if "load_images" not in st.session_state:
    st.session_state["load_images"] = {}

if "last_uploaded_filename" not in st.session_state:
    st.session_state["last_uploaded_filename"] = ""

# --- SITE & CITY HELPERS ---
def extract_store_number(site_str):
    clean_s = str(site_str).strip()
    if "SMITH" in clean_s.upper():
        return "SMITH OIL"
    match = re.search(r'\b(\d{2,5})\b', clean_s)
    if match:
        return match.group(1)
    return clean_s.upper()

def sanitize_city(city_str):
    c = str(city_str).strip().upper()
    if "ARCADI" in c:
        return "ARCADIA, WI"
    return c

# --- FORMAT TIMESTAMP TO 12-HOUR AM/PM ---
def format_datetime_to_ampm(dt_str):
    if not dt_str or str(dt_str).strip().lower() in ['', 'as scheduled', 'none', 'nan']:
        return "As Scheduled"
    
    cleaned = str(dt_str).strip()
    
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(cleaned[:19], fmt)
            return dt.strftime("%m/%d %I:%M %p")
        except ValueError:
            continue
            
    if "-" in cleaned and not cleaned.startswith("-"):
        parts = cleaned.split("-")
        if len(parts) == 2:
            left_fmt = format_datetime_to_ampm(parts[0].strip())
            right_fmt = format_datetime_to_ampm(parts[1].strip())
            if left_fmt != "As Scheduled" and right_fmt != "As Scheduled":
                return f"{left_fmt} - {right_fmt}"
                
    return cleaned

def _append_unique_pil_image(order_label, pil_img):
    out = io.BytesIO()
    pil_img.save(out, format="PNG", compress_level=1)
    png_bytes = out.getvalue()

    if order_label not in st.session_state["load_images"]:
        st.session_state["load_images"][order_label] = []
    if not any(item["bytes"] == png_bytes for item in st.session_state["load_images"][order_label]):
        st.session_state["load_images"][order_label].append({
            "bytes": png_bytes,
            "ext": "png"
        })

def _append_unique_raw_image(order_label, raw_bytes):
    pil_img = Image.open(io.BytesIO(raw_bytes))
    _append_unique_pil_image(order_label, pil_img)

# --- EMAIL SENDER HELPER (INLINE CLICKABLE PNG ATTACHMENTS + OPTIONAL MESSAGE) ---
def send_driver_email(driver_email, driver_name, assigned_orders, custom_message=""):
    app_password = (SENDER_PASSWORD or "").replace(" ", "").strip()
    if not app_password:
        return False, "Gmail App Password is not entered in the sidebar."
    
    all_images = []
    for order in assigned_orders:
        o_label = order.get("Order Label")
        safe_label = re.sub(r'[^A-Za-z0-9_-]+', '_', str(o_label or 'Load'))
        if o_label in st.session_state["load_images"] and st.session_state["load_images"][o_label]:
            for idx, img_data in enumerate(st.session_state["load_images"][o_label], start=1):
                all_images.append({
                    "bytes": img_data["bytes"],
                    "filename": f"{safe_label}_Snip_{idx}.png",
                    "cid": f"snip_{safe_label}_{idx}"
                })

    if not all_images and not (custom_message or "").strip():
        return False, "No snipped images attached to these loads and no message entered."

    try:
        msg = MIMEMultipart("related")
        msg["From"] = SENDER_EMAIL
        msg["To"] = driver_email
        msg["Subject"] = f"Waconia Transport Inc. - Dispatch Schedule for {driver_name}"

        msg_alt = MIMEMultipart("alternative")
        msg.attach(msg_alt)

        plain_parts = []
        if custom_message and custom_message.strip():
            plain_parts.append(custom_message.strip())
        if all_images:
            plain_parts.append(f"Attached dispatch images ({len(all_images)} PNG).")
        msg_alt.attach(MIMEText("\n\n".join(plain_parts) or "Dispatch schedule attached.", "plain"))

        html_parts = [
            "<html><body style='font-family: Arial, sans-serif; color: #333333;'>"
        ]

        if custom_message and custom_message.strip():
            formatted_msg = custom_message.strip().replace("\n", "<br>")
            html_parts.append(f"<p style='font-size: 15px; margin-bottom: 16px;'>{formatted_msg}</p>")

        for item in all_images:
            html_parts.append(
                f"<div style='margin-bottom: 14px;'>"
                f"<img src='cid:{item['cid']}' alt='{item['filename']}' "
                f"style='max-width: 100%; height: auto; border: 1px solid #ccc; display: block;' />"
                f"</div>"
            )
        html_parts.append('<br><br><img src="cid:waconia_logo" alt="Waconia Transport Inc." width="160">')
        html_parts.append("</body></html>")
        msg_alt.attach(MIMEText("".join(html_parts), "html"))

        for item in all_images:
            mime_img = MIMEImage(item["bytes"], _subtype="png")
            mime_img.add_header("Content-ID", f"<{item['cid']}>")
            mime_img.add_header("Content-Disposition", "inline", filename=item["filename"])
            msg.attach(mime_img)
        try:
            with open("logo.png", "rb") as f:
                logo_part = MIMEImage(f.read(), _subtype="png")
                logo_part.add_header("Content-ID", "<waconia_logo>")
                logo_part.add_header("Content-Disposition", "inline", filename="logo.png")
                msg.attach(logo_part)
        except Exception:
            pass
        if int(SMTP_PORT) == 465:
            server = smtplib.SMTP_SSL(SMTP_SERVER, 465, timeout=15)
            server.login(SENDER_EMAIL, app_password)
            server.send_message(msg)
            server.quit()
        else:
            server = smtplib.SMTP(SMTP_SERVER, int(SMTP_PORT), timeout=15)
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(SENDER_EMAIL, app_password)
            server.send_message(msg)
            server.quit()

        return True, "Email sent successfully!"
    except smtplib.SMTPAuthenticationError:
        return False, "Authentication failed. Please verify that your Gmail App Password is correct and 2-Step Verification is enabled."
    except Exception as e:
        return False, f"Connection/send error: {str(e)}"

# ==========================================
# 🚚 SIDEBAR: DRIVER ROSTER
# ==========================================
st.sidebar.header("🚚 Driver Roster")

with st.sidebar.expander("➕ Add New Driver"):
    new_d_name = st.text_input("Driver Name")
    new_d_email = st.text_input("Email")
    new_d_phone = st.text_input("Cell Phone")
    new_d_home = st.text_input("Home City / Base (e.g. Atwater, MN)")
    new_d_mn_only = st.checkbox("🔒 MN Only (In-State Loads Only)")
            
    if st.button("Save New Driver"):
        if new_d_name:
            st.session_state["drivers"].append({
                "name": new_d_name, 
                "email": new_d_email, 
                "phone": new_d_phone,
                "available": True, 
                "home_city": new_d_home.strip(), 
                "mn_only": new_d_mn_only
            })
            save_json_file(DRIVERS_FILE, st.session_state["drivers"])
            st.sidebar.success(f"Added {new_d_name}!")
            st.rerun()

for idx, d in enumerate(st.session_state["drivers"]):
    with st.sidebar.expander(f"{d['name']} ({'Active' if d['available'] else 'Off'})"):
        edit_name = st.text_input("Name", value=d["name"], key=f"edit_name_{idx}")
        edit_email = st.text_input("Email", value=d.get("email", ""), key=f"edit_email_{idx}")
        edit_phone = st.text_input("Phone", value=d.get("phone", ""), key=f"edit_phone_{idx}")
        edit_home = st.text_input("Home City", value=d.get("home_city", ""), key=f"edit_home_{idx}")
        edit_mn_only = st.checkbox("🔒 MN Only (In-State Loads Only)", value=d.get("mn_only", False), key=f"edit_mn_{idx}")
        edit_avail = st.checkbox("Available", value=d["available"], key=f"edit_avail_{idx}")
        
        col_upd, col_del = st.columns([2, 1])
        with col_upd:
            if st.button("Update Driver", key=f"update_driver_{idx}"):
                old_name = d["name"]
                st.session_state["drivers"][idx] = {
                    "name": edit_name, "email": edit_email, "phone": edit_phone,
                    "available": edit_avail, "home_city": edit_home.strip(), "mn_only": edit_mn_only
                }
                if old_name != edit_name:
                    st.session_state["load_assignments"] = {
                        k: (edit_name if v == old_name else v)
                        for k, v in st.session_state["load_assignments"].items()
                    }
                save_json_file(DRIVERS_FILE, st.session_state["drivers"])
                st.success("Saved Driver Settings!")
                st.rerun()
        with col_del:
            if st.button("🗑️ Delete", key=f"delete_driver_{idx}"):
                deleted_name = d["name"]
                st.session_state["load_assignments"] = {
                    k: v for k, v in st.session_state["load_assignments"].items() if v != deleted_name
                }
                st.session_state["drivers"].pop(idx)
                save_json_file(DRIVERS_FILE, st.session_state["drivers"])
                st.rerun()

# --- FILE PARSER WITH FULL WINDOW ROBUST EXTRACTION ---
def parse_dispatch_text(text_data):
    orders_dict = {}
    
    try:
        delimiter = '\t' if '\t' in text_data[:1000] else ','
        reader = csv.DictReader(io.StringIO(text_data), delimiter=delimiter)
        
        def get_field(row, target_names):
            for k, v in row.items():
                if k and any(t.lower() == str(k).strip().lower() for t in target_names):
                    if v is not None and str(v).strip().lower() not in ['', 'nan', 'none']:
                        return str(v).strip()
            for k, v in row.items():
                if k and any(t.lower() in str(k).strip().lower() for t in target_names):
                    if v is not None and str(v).strip().lower() not in ['', 'nan', 'none']:
                        return str(v).strip()
            return ''

        def extract_full_window(row):
            window_parts = []
            for k, v in row.items():
                if k and any(kw in str(k).lower() for kw in ['delivery', 'window', 'date', 'time', 'from', 'to']):
                    if v is not None and str(v).strip().lower() not in ['', 'nan', 'none', 'as scheduled']:
                        val_str = str(v).strip()
                        if val_str not in window_parts:
                            window_parts.append(val_str)
            
            if len(window_parts) >= 2:
                return f"{format_datetime_to_ampm(window_parts[0])} - {format_datetime_to_ampm(window_parts[1])}"
            elif len(window_parts) == 1:
                return format_datetime_to_ampm(window_parts[0])
            return "As Scheduled"

        for row in reader:
            norm_row = {str(k).strip().lower(): v for k, v in row.items() if k}
            
            po_num = ""
            for k in ['order_num', 'order_number', 'order number', 'order #', 'load #', 'load number', 'po #', 'po number']:
                if k in norm_row and norm_row[k]:
                    po_num = str(norm_row[k]).strip()
                    break
            
            if not po_num:
                continue
            
            if po_num not in orders_dict:
                deliv_window = extract_full_window(row)

                orders_dict[po_num] = {
                    "PO Number": po_num,
                    "Delivery Window": deliv_window,
                    "Loads": [],
                    "_drops_map": {}
                }
            
            load_prod = get_field(row, ['load_finished_product', 'finished_product', 'product', 'load product'])
            load_vol = get_field(row, ['load_volume', 'volume', 'gallons', 'qty'])
            if load_prod and load_vol:
                existing_loads = orders_dict[po_num]["Loads"]
                if not any(l["Product"] == load_prod and l["Volume"] == load_vol for l in existing_loads):
                    orders_dict[po_num]["Loads"].append({"Product": load_prod, "Volume": load_vol})
            
            drop_site = get_field(row, ['drop_site']) or get_field(row, ['store', 'store #', 'site'])
            drop_vol = get_field(row, ['drop_volume', 'drop volume', 'qty', 'gallons']) or load_vol
            drop_prod = get_field(row, ['drop_product', 'finished_product', 'product']) or load_prod
            
            if not drop_site:
                continue

            clean_site_key = extract_store_number(drop_site)
            csv_city = sanitize_city(get_field(row, ['drop_city', 'store_city', 'delivery_city', 'city', 'dest_city']))

            drops_map = orders_dict[po_num]["_drops_map"]
            if clean_site_key not in drops_map:
                drops_map[clean_site_key] = {
                    "Site": clean_site_key,
                    "City": csv_city,
                    "Products": []
                }
            elif csv_city and not drops_map[clean_site_key]["City"]:
                drops_map[clean_site_key]["City"] = csv_city
            
            if drop_prod and drop_vol:
                drops_map[clean_site_key]["Products"].append({
                    "Product": drop_prod,
                    "Volume": drop_vol
                })

        final_orders = []
        for idx, (po_num, o_data) in enumerate(orders_dict.items(), start=1):
            drops_list = list(o_data["_drops_map"].values())
            if not o_data["Loads"] and drops_list and drops_list[0]["Products"]:
                o_data["Loads"] = [{"Product": p["Product"], "Volume": p["Volume"]} for p in drops_list[0]["Products"]]
                
            final_orders.append({
                "Order Label": f"LOAD {idx}",
                "PO Number": o_data["PO Number"],
                "Delivery Window": o_data["Delivery Window"],
                "Loads": o_data["Loads"],
                "Drops": drops_list
            })
        return final_orders

    except Exception as e:
        st.error(f"Error parsing text data: {e}")
    
    return []

# --- MAIN APP UI & CENTERED LARGER LOGO HEADER ---
col_logo_left, col_logo_center, col_logo_right = st.columns([1, 3, 1])
with col_logo_center:
    if os.path.exists("logo.png"):
        st.image("logo.png", width=450)
    else:
        st.markdown("<h1 style='text-align: center;'>🚛 Waconia Transport Inc.</h1>", unsafe_allow_html=True)

st.markdown("---")

# 📋 FLEET AVAILABILITY BOARD
st.subheader("📋 Fleet Availability Board")
cols = st.columns(min(len(st.session_state["drivers"]), 4)) if len(st.session_state["drivers"]) > 0 else st.columns(1)
for idx, d in enumerate(st.session_state["drivers"]):
    col_target = cols[idx % len(cols)]
    with col_target:
        new_status = st.checkbox(f"🟢 {d['name']}" if d['available'] else f"🔴 {d['name']}", value=d['available'], key=f"top_avail_{idx}")
        if new_status != d['available']:
            st.session_state["drivers"][idx]['available'] = new_status
            save_json_file(DRIVERS_FILE, st.session_state["drivers"])
            st.rerun()
        home_display = d.get('home_city', '') or '⚠️ No Home Set'
        mn_badge = "<span style='color:orange;'> [MN Only]</span>" if d.get('mn_only') else ""
        st.caption(f"🏠 {home_display}{mn_badge}", unsafe_allow_html=True)

st.markdown("---")

# LOAD IMPORT & MANUAL ADD SECTION
col_upload, col_manual = st.columns([1, 1])

with col_upload:
    st.subheader("1️⃣ Upload Dispatch File")
    uploaded_file = st.file_uploader("📂 Upload Dispatch Spreadsheet (CSV)", type=["csv", "xlsx", "xls"])
    if uploaded_file is not None:
        if uploaded_file.name != st.session_state["last_uploaded_filename"]:
            file_bytes = uploaded_file.getvalue()
            file_text = file_bytes.decode('utf-8', errors='ignore')
            file_orders = parse_dispatch_text(file_text)
            if file_orders:
                existing_po_nums = {o["PO Number"] for o in file_orders}
                manual_loads = [o for o in st.session_state["fetched_loads"] if o["PO Number"] not in existing_po_nums and "SMITH" in o["PO Number"].upper()]
                
                combined_loads = file_orders + manual_loads
                for idx, ord_item in enumerate(combined_loads, start=1):
                    ord_item["Order Label"] = f"LOAD {idx}"

                st.session_state["fetched_loads"] = combined_loads
                st.session_state["last_uploaded_filename"] = uploaded_file.name
                st.success(f"Successfully imported {len(file_orders)} loads!")

with col_manual:
    st.subheader("➕ Add Manual Load")
    with st.expander("📝 Fast Manual Load Entry", expanded=True):
        m_po_num = st.text_input("P.O. # / Name", value="SMITH OIL", key="manual_po_num")
        m_drop_site = st.text_input("Drop Location / Account / City", value="SMITH OIL", key="manual_drop")
        
        if st.button("➕ Add Load to Review List", type="primary"):
            if m_po_num and m_drop_site:
                clean_site = extract_store_number(m_drop_site)

                new_order = {
                    "Order Label": f"LOAD {len(st.session_state['fetched_loads']) + 1}",
                    "PO Number": m_po_num.strip(),
                    "Delivery Window": "As Scheduled",
                    "Loads": [{"Product": "Wholesale Load", "Volume": "See Attached Snip"}],
                    "Drops": [{
                        "Site": clean_site,
                        "City": "",
                        "Products": [{"Product": "Wholesale Load", "Volume": "See Attached Snip"}]
                    }]
                }
                
                st.session_state["fetched_loads"] = [o for o in st.session_state["fetched_loads"] if o["PO Number"] != m_po_num.strip()]
                st.session_state["fetched_loads"].append(new_order)
                
                for idx, ord_item in enumerate(st.session_state["fetched_loads"], start=1):
                    ord_item["Order Label"] = f"LOAD {idx}"

                st.success(f"Added Manual Load '{m_po_num}'!")
                st.rerun()

if st.session_state["fetched_loads"]:
    if st.button("🗑️ Clear All Current Loads"):
        st.session_state["fetched_loads"] = []
        st.session_state["load_assignments"] = {}
        st.session_state["load_images"] = {}
        st.session_state["last_uploaded_filename"] = ""
        st.success("Cleared all loads!")
        st.rerun()

loads_to_display = st.session_state["fetched_loads"]

if loads_to_display:
    st.markdown("---")
    st.subheader("2️⃣ Review Loads & Attach Snips")
    st.caption("On desktop, snip (`Win + Shift + S`) and click **📋 Paste Image**. On mobile, tap **Upload image** below to pick a screenshot from your phone.")

    active_drivers_list = [d['name'] for d in st.session_state["drivers"] if d['available']]
    
    unassigned_orders = [o for o in loads_to_display if o.get('Order Label') not in st.session_state["load_assignments"]]
    if unassigned_orders:
        st.markdown("#### ⚠️ Unassigned Loads & Review List")
        for order in unassigned_orders:
            o_label = order.get('Order Label')
            po_num = order.get('PO Number')
            deliv_win = order.get('Delivery Window', 'As Scheduled')

            # --- TOP ORDER & FULL DELIVERY WINDOW CARD ---
            st.markdown(
                f"""
                <div style="border: 1px solid #e0e0e0; border-radius: 8px; padding: 12px 16px; margin-bottom: 5px; background-color: #ffffff;">
                    <div style="font-size: 15px; color: #333333; margin-bottom: 6px;"><strong>Order Number:</strong> &nbsp;&nbsp;&nbsp;&nbsp; {po_num}</div>
                    <div style="font-size: 15px; color: #333333;"><strong>Delivery Window:</strong> &nbsp; <span style="color: #dc3545; font-size: 16px; font-weight: bold;">{deliv_win}</span></div>
                </div>
                """,
                unsafe_allow_html=True
            )

            # --- EXPANDER WITH BLUE LOAD HEADER ---
            with st.expander(f"🔵 **{o_label}**", expanded=True):
                col_info, col_drop, col_assign = st.columns([2, 1, 1])
                
                with col_info:
                    st.markdown(f"📦 **P.O. #:** `{po_num}` &nbsp;|&nbsp; ⏱️ **Window:** <span style='color: #dc3545; font-weight: bold;'>{deliv_win}</span>", unsafe_allow_html=True)
                    st.markdown("📍 **Drops:**")
                    for drp in order.get('Drops', []):
                        display_c = drp.get('City', '')
                        city_badge = f"<span style='color:green;'>— {display_c}</span>" if display_c else ""
                        st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;• <strong>Store/Account #{drp['Site']}</strong> {city_badge}", unsafe_allow_html=True)
                        for prod in drp.get('Products', []):
                            st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;↳ {prod['Product']} — <strong>{prod['Volume']}</strong>", unsafe_allow_html=True)

                with col_drop:
                    st.markdown("🖼️ **Attach Snipped Images:**")
                    pasted_res = paste_image_button(
                        label="📋 Paste Image",
                        key=f"paste_btn_{o_label}",
                        errors="ignore"
                    )
                    if pasted_res and getattr(pasted_res, "image_data", None) is not None:
                        _append_unique_pil_image(o_label, pasted_res.image_data)

                    uploaded_snip_files = st.file_uploader(
                        "Upload image",
                        type=["png", "jpg", "jpeg", "webp"],
                        accept_multiple_files=True,
                        key=f"upload_snip_{o_label}",
                        label_visibility="collapsed"
                    )
                    if uploaded_snip_files:
                        for up_img in uploaded_snip_files:
                            _append_unique_raw_image(o_label, up_img.getvalue())

                    if o_label in st.session_state["load_images"] and st.session_state["load_images"][o_label]:
                        st.caption(f"✅ {len(st.session_state['load_images'][o_label])} PNG image(s) attached:")
                        for img_idx, img_item in enumerate(st.session_state["load_images"][o_label]):
                            st.image(img_item["bytes"], caption=f"Snip #{img_idx + 1}", width=180)
                            if st.button("🗑️ Remove", key=f"rm_img_{o_label}_{img_idx}"):
                                st.session_state["load_images"][o_label].pop(img_idx)
                                if not st.session_state["load_images"][o_label]:
                                    del st.session_state["load_images"][o_label]
                                st.rerun()

                with col_assign:
                    st.markdown("**Assign Driver:**")
                    assigned_d = st.selectbox("Select Driver:", options=["-- Select --"] + active_drivers_list, key=f"unassigned_{o_label}")
                    if assigned_d != "-- Select --":
                        st.session_state["load_assignments"][o_label] = assigned_d
                        st.rerun()

    st.markdown("---")
    st.subheader("3️⃣ Driver Schedule & Dispatch Control")

    for d_name in active_drivers_list:
        driver_obj = next((d for d in st.session_state["drivers"] if d['name'] == d_name), {})
        driver_home = driver_obj.get('home_city', '')
        driver_email = driver_obj.get('email', '')
        assigned_orders = [o for o in loads_to_display if st.session_state["load_assignments"].get(o.get('Order Label')) == d_name]

        mn_tag = " (MN Only)" if driver_obj.get("mn_only") else ""
        with st.expander(f"👤 {d_name}{mn_tag} — ({len(assigned_orders)} Loads) | 🏠 Base: {driver_home if driver_home else 'None Set'}", expanded=True):
            if not assigned_orders:
                st.caption("No loads assigned.")
            else:
                for order in assigned_orders:
                    o_label = order.get('Order Label')
                    po_num = order.get('PO Number')
                    deliv_win = order.get('Delivery Window', 'As Scheduled')
                    
                    col_info, col_swap = st.columns([3, 1])
                    
                    with col_info:
                        st.markdown(
                            f"""
                            <div style="background-color: #f8f9fa; border-left: 4px solid #0056b3; padding: 8px 12px; margin-bottom: 8px;">
                                <span style="color: #0056b3; font-size: 16px; font-weight: bold;">{o_label}</span><br>
                                Order Number: <code>{po_num}</code> | Delivery Window: <span style="color: #dc3545; font-weight: bold;">{deliv_win}</span>
                            </div>
                            """,
                            unsafe_allow_html=True
                        )
                        st.markdown("📍 **Drops:**")
                        for drp in order.get('Drops', []):
                            display_c = drp.get('City', '')
                            city_badge = f"— {display_c}" if display_c else ""
                            st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;• <strong>Store/Account #{drp['Site']}</strong> {city_badge}", unsafe_allow_html=True)
                            for prod in drp.get('Products', []):
                                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;↳ {prod['Product']} — <strong>{prod['Volume']}</strong>", unsafe_allow_html=True)

                        if o_label in st.session_state["load_images"] and st.session_state["load_images"][o_label]:
                            st.caption(f"📎 {len(st.session_state['load_images'][o_label])} PNG screenshot(s) ready to attach inline.")

                    with col_swap:
                        st.markdown("**Reassign Load:**")
                        reassign_options = ["-- Unassign --"] + active_drivers_list
                        current_idx = reassign_options.index(d_name) if d_name in reassign_options else 0
                        new_driver = st.selectbox(
                            f"Move {o_label} to:",
                            options=reassign_options,
                            index=current_idx,
                            key=f"swap_{o_label}"
                        )
                        if new_driver == "-- Unassign --":
                            del st.session_state["load_assignments"][o_label]
                            st.rerun()
                        elif new_driver != d_name:
                            st.session_state["load_assignments"][o_label] = new_driver
                            st.rerun()

                    st.markdown("---")

                custom_note = st.text_area(
                    f"💬 Optional Message for {d_name} (Included above images):",
                    placeholder="e.g. Here are your loads for tomorrow morning...",
                    key=f"msg_{d_name}",
                    height=68
                )

                if st.button(f"📧 Email Snips to {d_name}", key=f"email_{d_name}"):
                    if not driver_email:
                        st.error(f"No email address found for {d_name}!")
                    else:
                        success, err_msg = send_driver_email(driver_email, d_name, assigned_orders, custom_note)
                        if success:
                            st.success(f"PNG snips successfully emailed to {d_name} ({driver_email})!")
                        else:
                            st.error(f"Failed to send email: {err_msg}")
else:
    st.info("👋 Upload a dispatch spreadsheet file above or add a manual load to get started.")
