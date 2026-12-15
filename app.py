# app.py: "Where is my order?" page for the Daily Brew support team.
# Run: .venv/bin/streamlit run app.py

from datetime import date, datetime

import pandas as pd
import streamlit as st

import wismo

st.set_page_config(page_title="Where is my order? · Daily Brew", layout="wide")
st.title("Where is my order?")

orders = wismo.load_orders()
tickets = wismo.load_tickets()
today = date.today()
multi = wismo.multi_ticket_phones(tickets)

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

ORDER_COLS = ["order_id", "customer_name", "customer_phone", "created_at", "status",
              "courier", "awb", "shipped_at", "items", "total", "pincode"]


def orders_table(rows):
    df = pd.DataFrame(rows, columns=ORDER_COLS)
    delayed = [wismo.is_delayed(r, today) for r in rows]

    def highlight(row):
        color = "background-color: #fde2e1" if delayed[row.name] else ""
        return [color] * len(row)

    return df.style.apply(highlight, axis=1)


search_tab, tickets_tab, flags_tab = st.tabs(["Search", "Open tickets", "Flags"])

# --- Search ---------------------------------------------------------------
with search_tab:
    query = st.text_input("Phone, order ID or AWB", placeholder="e.g. 9876500011, DB10233, DL883201")
    if query:
        found = wismo.search(query, orders)
        if not found:
            st.info("No orders found.")
        else:
            c = found[0]
            st.markdown(f"**{c['customer_name']}** · {c['customer_phone']} · {len(found)} order(s), newest first")
            st.dataframe(orders_table(found), hide_index=True, width="stretch")
            if any(wismo.is_delayed(r, today) for r in found):
                st.caption("Red rows: shipped more than 7 days ago and still not delivered.")

# --- Open tickets ---------------------------------------------------------
with tickets_tab:
    open_tickets = sorted(
        (t for t in tickets if t["status"] == "open"),
        key=lambda t: t["created_at"], reverse=True,
    )
    st.caption(f"{len(open_tickets)} open ticket(s), newest first")

    for t in open_tickets:
        order = wismo.latest_order(t["customer_phone"], orders)
        with st.container(border=True):
            when = datetime.fromisoformat(t["created_at"]).strftime("%d %b %Y, %H:%M")
            who = order["customer_name"] if order else "Unknown customer"
            st.markdown(f"**{t['ticket_id']}** · {t['channel']} · {when} · {who} ({t['customer_phone']})")
            st.markdown(f"> {t['message']}")

            badges = []
            if order and wismo.is_delayed(order, today):
                badges.append(":red-badge[Shipped >7 days, not delivered]")
            if t["customer_phone"] in multi:
                badges.append(f":orange-badge[{multi[t['customer_phone']]} open tickets]")
            if order is None:
                badges.append(":gray-badge[No orders for this phone]")
            if badges:
                st.markdown(" ".join(badges))

            if order:
                st.markdown(
                    f"Latest order **{order['order_id']}** · {order['status']} · "
                    f"{order['items']} · ₹{order['total']}"
                    + (f" · {order['courier']} AWB {order['awb']}" if order["awb"] else "")
                )

            reply = st.text_area(
                "Reply (edit before sending)",
                value=wismo.suggest_reply(t, order),
                key=f"reply_{t['ticket_id']}",
                height=110,
            )
            if st.button("Send", key=f"send_{t['ticket_id']}", type="primary"):
                wismo.send_reply(t["ticket_id"], reply)
                st.session_state["flash"] = f"Reply to {t['ticket_id']} saved; ticket closed."
                st.rerun()

# --- Flags ----------------------------------------------------------------
with flags_tab:
    delayed = [o for o in orders if wismo.is_delayed(o, today)]
    st.subheader(f"Shipped more than 7 days ago, not delivered ({len(delayed)})")
    if delayed:
        df = pd.DataFrame(delayed, columns=ORDER_COLS)
        df.insert(5, "days_since_shipped", [
            (today - datetime.fromisoformat(o["shipped_at"]).date()).days for o in delayed
        ])
        st.dataframe(df.sort_values("days_since_shipped", ascending=False),
                     hide_index=True, width="stretch")

    st.subheader(f"Customers with more than 1 open ticket ({len(multi)})")
    if multi:
        rows = []
        for phone, n in multi.items():
            order = wismo.latest_order(phone, orders)
            ids = [t["ticket_id"] for t in tickets if t["customer_phone"] == phone and t["status"] == "open"]
            rows.append({"customer_phone": phone,
                         "customer_name": order["customer_name"] if order else "",
                         "open_tickets": n, "ticket_ids": ", ".join(ids)})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
