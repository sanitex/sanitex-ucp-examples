# ePromo for Odoo 13: user guide

The ePromo plugin connects your Odoo to your **ePromo business account**. You can:

- search the ePromo catalogue with **your own prices**, stock and selling rules;
- order through ordinary **Odoo purchase orders**, paid from your company's **ePromo credit account**;
- choose a **delivery slot** and see the delivery fee, minimum order and free-delivery threshold before you confirm;
- **restock automatically** every night from your Odoo reordering rules;
- receive the goods and record the bill with Odoo's standard receipts and vendor bills, with **VAT that matches ePromo's**.

Each of your ePromo delivery addresses is linked to one Odoo warehouse. When you order for a warehouse, ePromo delivers to that address.

> **Start in the sandbox.** You first connect your Odoo to ePromo's **sandbox** (a test system; ePromo gives you its address together with your sandbox account, write to **andrius.st@sanitex.eu**), try everything end to end, and then switch to **production** (`https://ucp.epromo.lt`). See [section 11](#11-going-live-from-the-sandbox-to-production). Orders placed in the sandbox go to ePromo's test system, not to production.
>
> The screenshots come from a sample company, *UAB Skani picerija*, a pizzeria with two kitchens, connected to the ePromo sandbox. The ePromo company it orders for, its addresses, the people, ids, order numbers and credit figures in the screenshots are invented examples. Your company names, addresses, products and prices will differ.

---

## Contents

1. [Before you start](#1-before-you-start)
2. [Install the plugin](#2-install-the-plugin)
3. [The ePromo menu](#3-the-epromo-menu)
4. [Settings](#4-settings)
5. [Connect your ePromo account](#5-connect-your-epromo-account)
6. [Link ePromo delivery addresses to your warehouses](#6-link-epromo-delivery-addresses-to-your-warehouses)
7. [Search the catalogue and link products](#7-search-the-catalogue-and-link-products)
8. [Order from ePromo](#8-order-from-epromo)
9. [Receive the goods and record the bill](#9-receive-the-goods-and-record-the-bill)
10. [Automatic nightly restocking](#10-automatic-nightly-restocking)
11. [Going live: from the sandbox to production](#11-going-live-from-the-sandbox-to-production)
12. [Keeping the connection healthy](#12-keeping-the-connection-healthy)
13. [Troubleshooting](#13-troubleshooting)
14. [Security and privacy](#14-security-and-privacy)
15. [Glossary](#15-glossary)

---

## 1. Before you start

You need:

| | |
|---|---|
| **Odoo 13** (Community or Enterprise) | With the **Inventory** and **Purchase** apps. The plugin installs them if they're missing. |
| **An ePromo business account** | The email and password you use on e-PROMO (the same account works for Officeday). It must belong to at least one company with an ePromo **credit account**. For the sandbox, ePromo gives you a sandbox account. |
| **Your Odoo's public address** | The address your team types to open Odoo, for example `https://erp.yourcompany.lt`. Use HTTPS in production. |
| **A `client_id` from ePromo** | ePromo issues one per Odoo installation **and per environment**: first a sandbox one, later a production one. See [Registration](#registration-one-time-setup-with-epromo) below. |
| **Accounting with VAT** | Odoo's **Invoicing** or **Accounting** app with your purchase VAT taxes, normally from the **Lithuanian localization** (`l10n_lt`). See [VAT setup](#vat-setup). |
| **Administrator rights in Odoo** | For installing and the first-time setup only. |

---

## 2. Install the plugin

The plugin has two modules:

| Module | What it does |
|---|---|
| **ePromo UCP Base** (`ucp_epromo_base`) | The connection to ePromo: sign-in, company channels, catalogue, credit. |
| **ePromo UCP Procurement (Native Purchase)** (`ucp_epromo_purchase`) | Ordering through Odoo purchase orders, delivery slots, nightly restocking. |

The plugin package has a folder per Odoo version: **`addons/13/`** is the one for Odoo 13. Use only that one: the modules of another version don't install on Odoo 13.

### What the Odoo server needs

| | |
|---|---|
| **Odoo 13** | Community or Enterprise, installed the usual way (Odoo's packages or from source), running as a service. |
| **Python packages** | `requests` (part of Odoo) and `cryptography`, which checks the signature on ePromo's order updates. Odoo 13 runs on Python 3.6–3.8 and doesn't include `cryptography`: install it as in step 2 below. |
| **Internet access** | Odoo must reach ePromo over HTTPS: `ucp.epromo.lt` for production, and the sandbox address ePromo gives you with your sandbox access. |
| **A public HTTPS address** | ePromo returns you to Odoo after you sign in, and sends order updates (status, payment) to `/ucp/epromo/webhook`. Behind a reverse proxy (nginx, Cloudflare, …), pass the whole site through, including `/.well-known/ucp` and `/ucp/epromo/…`, and set `proxy_mode = True` in Odoo's configuration file. |

### Install

The commands are for a Linux server where Odoo runs as the `odoo` user under the service `odoo`, with its configuration in `/etc/odoo/odoo.conf`. Adapt the names to your installation.

1. Copy the two folders into a directory listed in Odoo's `addons_path`, for example `/opt/odoo/custom-addons`:

   ```bash
   sudo cp -r addons/13/ucp_epromo_base addons/13/ucp_epromo_purchase /opt/odoo/custom-addons/
   sudo chown -R odoo: /opt/odoo/custom-addons/ucp_epromo_base /opt/odoo/custom-addons/ucp_epromo_purchase
   ```

   If that directory isn't in `addons_path` yet, add it in `/etc/odoo/odoo.conf`, e.g. `addons_path = /usr/lib/python3/dist-packages/odoo/addons,/opt/odoo/custom-addons`.

2. Install `cryptography` for the Python that runs Odoo 13. Upgrade `pip` first, so it downloads a ready-built package instead of compiling one; versions below 42 still support Python 3.7:

   ```bash
   sudo python3 -m pip install --upgrade "pip<24"
   sudo python3 -m pip install "cryptography>=3.4,<42"
   python3 -c "import cryptography; print(cryptography.__version__)"
   ```

   If Odoo runs in a virtualenv, use that virtualenv's `python3` instead.

3. Restart Odoo:

   ```bash
   sudo systemctl restart odoo
   ```

4. In Odoo, turn on **developer mode**: *Settings ▸ Activate the developer mode*.
5. Open **Apps ▸ Update Apps List ▸ Update**.
6. In **Apps**, remove the *Apps* filter, search for **ePromo**, and click **Install** on **ePromo UCP Procurement (Native Purchase)**. This installs *ePromo UCP Base* as well.

Instead of steps 4–6 you can install from the command line, with the service stopped:

```bash
sudo systemctl stop odoo
sudo -u odoo odoo -c /etc/odoo/odoo.conf -d YOUR_DATABASE -i ucp_epromo_purchase --stop-after-init
sudo systemctl start odoo
```

![The two ePromo modules in the Apps list](img/02-apps-installed.png)

After installation an **ePromo** app appears in the main menu.

![Main menu with the ePromo app](img/01-home-apps.png)

### Update to a newer version of the plugin

1. Replace the two folders with the new ones from `addons/13/`.
2. Upgrade the modules, with the service stopped:

   ```bash
   sudo systemctl stop odoo
   sudo -u odoo odoo -c /etc/odoo/odoo.conf -d YOUR_DATABASE -u ucp_epromo_base,ucp_epromo_purchase --stop-after-init
   sudo systemctl start odoo
   ```

   Or restart Odoo and click **Upgrade** on *ePromo UCP Procurement (Native Purchase)* in **Apps**.

Settings, the ePromo connection, warehouse and product links and orders are kept.

### Who can do what

The plugin adds two access groups. Set them per user under *Settings ▸ Users ▸ (user) ▸ ePromo UCP*.

| Group | Can |
|---|---|
| **ePromo Procurement / User** | Search the catalogue, add items to purchase orders, link products to ePromo items, see ePromo orders. |
| **ePromo Procurement / Manager** | Everything a User can, plus **Configuration**: settings, connecting the ePromo account, linking warehouses. The Odoo administrator gets this group automatically. |

To create and confirm purchase orders, people also need the usual Odoo **Purchase** rights.

---

## 3. The ePromo menu

![The ePromo menu](img/04-configuration-menu.png)

| Menu | What it's for |
|---|---|
| **Catalogue Search** | Search ePromo's catalogue for a warehouse, link products to ePromo items, and add them to an order. This is also the ePromo app's opening screen. |
| **ePromo Orders (POs)** | All purchase orders that go to ePromo (drafts and placed orders). |
| **Configuration ▸ Settings** | The plugin's settings page. Start here. |
| **Configuration ▸ Connection** | Technical connection details read from ePromo. You rarely need it. |
| **Configuration ▸ Account** | The signed-in ePromo account and its company channels. |
| **Configuration ▸ Ordering Contexts** | All your ePromo company channels and delivery addresses, and which Odoo warehouse each one is linked to. |
| **Configuration ▸ Product Mapping** | Which Odoo product corresponds to which ePromo item. |

---

## 4. Settings

Open **ePromo ▸ Configuration ▸ Settings**. The same page is under *Settings ▸ ePromo UCP*. It has five sections.

![ePromo settings, before connecting](img/05-settings.png)

### ePromo merchant

| Field | Meaning |
|---|---|
| **ePromo base URL** | ePromo's address. **Production:** `https://ucp.epromo.lt` (the default). **Sandbox:** the address ePromo gives you with your sandbox access. A `client_id` works only with the address it was issued for. |
| **client_id** | The identifier ePromo issued for **this** Odoo (see Registration below). Paste it here and click **Save**. |

### ePromo account

Shows whether an ePromo account is connected:

| Badge | Meaning |
|---|---|
| **Not connected** | Nobody has signed in yet. **Connect to ePromo** appears once the base URL and client_id are saved. |
| **Connected** | Signed in. It shows who is signed in, how many companies, company channels and delivery addresses came through, how many are linked to a warehouse, and when the session renews next. |
| **Reconnect required** | ePromo ended the session (see [section 12](#12-keeping-the-connection-healthy)). Click **Reconnect now**. |

Buttons:

- **Connect to ePromo**: sign in for the first time ([section 5](#5-connect-your-epromo-account)).
- **Reconnect**: sign in again, for example as a different ePromo user.
- **Open account →**: jump to the account page.

![Settings after connecting](img/05b-settings-connected.png)

### ePromo vendor

The supplier in Odoo that ePromo orders, receipts and bills are booked against. Leave it **empty** and the plugin creates and uses a supplier called **ePromo**. Pick an existing supplier if you already have one for ePromo, for example with your accounting details.

### Native purchasing

| Option | Meaning |
|---|---|
| **Auto-confirm nightly RFQs** | **Off** (recommended to start): the nightly restocking job creates a *Request for Quotation* that a buyer reviews and confirms. **On**: the job confirms it straight away, which **places the order on ePromo** and charges your credit account. If ePromo would change any quantity, the order is left as an RFQ for a person to check, even when this option is on. |

### Registration: one-time setup with ePromo

![Registration section and the Validate result](img/07-validate-result.png)

| Field | Meaning |
|---|---|
| **This Odoo public URL** | The address your team uses to open Odoo, for example `https://erp.yourcompany.lt`. No trailing slash. |
| **Redirect URI** | Built from the public URL: `…/ucp/epromo/callback`. ePromo sends you back here after you sign in. |
| **Hosted profile URL** | Built from the public URL: `…/.well-known/ucp`. Your Odoo publishes a small description of itself here, and ePromo uses it to recognise your Odoo. |
| **Validate settings** | Checks the setup **without signing in** and shows ✓ or ✗ for each check:<br>• *client_id set*<br>• *ePromo discovery OK*: Odoo reached ePromo and read its sign-in and shopping addresses<br>• *This Odoo serves its UCP profile*: your hosted profile URL answers |

**How to get your `client_id`:**

1. Set **This Odoo public URL** and click **Save**.
2. Copy the **Redirect URI** and **Hosted profile URL** (click **Copy Text** next to each).
3. Send both to your ePromo contact (or **andrius.st@sanitex.eu**) and ask for an Odoo connector `client_id` for the **sandbox**. Ask for the production one when you are ready to go live ([section 11](#11-going-live-from-the-sandbox-to-production)).
4. Paste the `client_id` you receive into **client_id**, **Save**, and click **Validate settings**.

> ePromo checks both addresses **character for character**. If you later change your Odoo's address (new domain, `http` → `https`, a different port), ask ePromo for a new `client_id`.

### The Connection screen (technical)

**ePromo ▸ Configuration ▸ Connection** shows the addresses Odoo read from ePromo: the shopping endpoint, issuer, and the authorization and token endpoints. Click **Discover endpoints** to re-read them, for example after ePromo announces a change. You don't need anything else on this screen.

![Connection details](img/08-connection-form.png)

> *Accounting (middle path) ▸ Auto-create vendor bills* has no effect with purchase orders. Bills are created with Odoo's standard **Create Bill** button ([section 9](#9-receive-the-goods-and-record-the-bill)).

### VAT setup

ePromo's business prices are **without VAT**. ePromo adds VAT on top: each product at its own rate (most food 21%, some products 9%, 5% or 0%), and 21% on delivery. Odoo does the same on your purchase orders and bills, using each product's **Vendor Taxes**. Set it up once so Odoo's VAT always equals ePromo's:

1. **Lithuanian accounting.** Use the Lithuanian fiscal localization (*Settings ▸ Invoicing ▸ Fiscal Localization*, package *Lithuania*), which brings the Lithuanian purchase VAT taxes.
2. **Default purchase tax and rounding.** In *Settings ▸ Invoicing ▸ Taxes*, set **Default Taxes ▸ Purchase Tax** to your 21% purchase VAT, and **Rounding Method** to **Round Globally**. ePromo rounds VAT once per rate for the whole order, which is what *Round Globally* does.

   ![Default purchase tax and rounding method](img/44-tax-settings.png)

3. **Prices to 4 decimals.** ePromo's exact net prices have more than 2 decimals, e.g. 1.7308 EUR a pack. Turn on developer mode, open *Settings ▸ Technical ▸ Database Structure ▸ Decimal Accuracy*, and set **Product Price** to **4**. Otherwise Odoo rounds 12 × 1.7308 = 20.77 down to 12 × 1.73 = 20.76.

   ![Product Price set to 4 decimals](img/45-decimal-accuracy.png)

4. **Each product's Vendor Taxes.** On every product you buy from ePromo, *Purchase ▸ Vendor Taxes* must be the rate ePromo charges for it. New products take the default from step 2. Change only the exceptions (9%, 5%, 0%); ePromo's invoice shows the rate for each product.

   ![Vendor Taxes on a product](img/41b-product-vendor-taxes.png)

5. **Delivery.** The plugin creates a service product **ePromo delivery** (code `EPROMO-DELIVERY`) for the delivery fee, with your default purchase tax. Check that it has the 21% purchase VAT.

The plugin never removes taxes from these lines. On every quote and placed order it compares Odoo's VAT and total with ePromo's and warns you if they differ ([The ePromo VAT check](#the-epromo-vat-check)).

---

## 5. Connect your ePromo account

This is done once, by a Manager. Odoo is then connected as that ePromo user, and everyone in your Odoo orders through that connection.

**Step 1.** On the settings page, click **Connect to ePromo**. Your browser opens ePromo's sign-in page.

![ePromo sign-in](img/09-epromo-login.png)

**Step 2.** Sign in with your e-PROMO email and password. Odoo never sees your password; only ePromo does. The line *Continue to …* names the connector you are signing in to.

**Step 3.** ePromo asks you to approve the connection.

![ePromo asks you to approve the connection](img/10-epromo-consent-full.png)

| Part of the page | Meaning |
|---|---|
| **… will be able to** | What Odoo may do in your name: search products and see your prices, manage the cart, place and pay for orders, see order history, see your name and email, your delivery addresses and your company's credit balance. |
| **Which account do you want to buy with?** | **Business** lists your companies and their delivery addresses; **Personal** lists your private addresses. Pick the address to start with. You can use the others later. |
| **Allow buying with my other addresses too** | **Recommended.** Odoo may then order for *any* of your addresses without asking again. If you leave it off, each other address needs a one-time approval the first time you use it ([section 6](#approving-an-address-later)). |

Click **Allow**.

**Step 4.** ePromo sends you back to Odoo, to the **account page**.

![The connected account](img/12-account-after-link.png)

| Field | Meaning |
|---|---|
| **Signed in as**, **ePromo email** | The ePromo user Odoo is connected as. |
| **Email verified** | Whether ePromo has verified that email. |
| **ePromo subject id** | ePromo's permanent ID for that user. |
| **Linked by** | The Odoo user who connected it. |
| **Token expires** | When the current session key expires. It lasts one hour and **renews automatically**, so you don't need to do anything. |
| **Warehouse binding** | How many company channels are linked to an Odoo warehouse. |
| **Granted scope** | The permissions you approved, in technical form. |
| **LINKED** ribbon | The connection is working. A red **Reconnect required** ribbon means ePromo ended it. |

Buttons at the top:

| Button | Use it to |
|---|---|
| **Re-link** | Sign in again: as a different ePromo user, or to approve more addresses. |
| **Sync contexts** | Re-read your companies and addresses from ePromo, for example after ePromo adds a new delivery address. Your warehouse links are kept. |
| **Refresh identity** | Re-read your name and email from ePromo. |

The **Company channels (B2B)** tab lists every company address you can order for. **Delivery addresses (B2C)** lists your personal addresses, if your ePromo user has any.

> Orders through this plugin are paid from a **company credit account**, so only **company channels (B2B)** can be used for ordering. Personal addresses are shown for information only.

---

## 6. Link ePromo delivery addresses to your warehouses

A **company channel** is one of your companies at one delivery address. Link each address you want to order for to **one Odoo warehouse**. From then on:

- orders for that warehouse go to that ePromo address, charged to that company's credit account;
- catalogue prices and stock are the ones for that address;
- the nightly restocking job orders for that warehouse.

**Step 1.** Open **ePromo ▸ Configuration ▸ Ordering Contexts**. The channels are grouped by company. Click a company to expand it.

![Company channels grouped by company](img/13-ordering-contexts-expanded.png)

| Column | Meaning |
|---|---|
| **Company**, **Channel**, **Address** | The ePromo company, its sales channel and the delivery address. |
| **Warehouse** | The Odoo warehouse this address delivers to. Empty means not linked yet. |
| **Linked to Odoo** | On when a warehouse is set. |
| **Consented** | On when you allowed Odoo to buy with this address. |

Filters in the search bar: **Company channels (B2B)**, **Delivery addresses (B2C)**, **Bound to a warehouse**, **Not bound**. You can group by **Company**, **Type** or **Warehouse**.

**Step 2.** Click the **Warehouse** cell of the address and choose the warehouse.

![Choosing the warehouse](img/14-bind-warehouse-dropdown.png)

**Step 3.** Click **Save**.

![Address linked to a warehouse](img/15-bound-contexts.png)

Link one address per warehouse. Leave addresses you don't order for empty.

### The company channel form

Open a channel (*Ordering Contexts*, or the ▶ icon on the account page) to see its details and two buttons.

![A company channel](img/16-context-form.png)

| Button | What it does |
|---|---|
| **Set active** | Makes this channel the one the connection works for. You normally **don't need it**: Odoo switches automatically whenever you work on an order for a warehouse. Use it to approve an address the first time (see below). |
| **Check credit** | Shows, in a small window, the company's credit standing: **Remaining** (how much you can still order for, or *no limit*), **blocked** (whether ePromo has stopped credit orders) and, only while credit is blocked, the **debt-cover %** (the surcharge ePromo adds on orders). |

![Set active](img/17-set-active.png)

![Check credit](img/18-check-credit.png)

### Approving an address later

If you didn't tick *Allow buying with my other addresses too* when you signed in, the first order for another address stops with *"This company channel needs a one-time consent on ePromo…"*. Then:

1. Open that channel and click **Set active**. An ePromo approval page opens in a new tab.
2. Approve it.
3. **Straight away**, go back to Odoo and click **Set active** again.

Do step 3 within the hour. Approving the page renews ePromo's side of the session, and Odoo picks up the renewal on that second **Set active**. If you wait longer, Odoo will ask you to reconnect ([section 12](#12-keeping-the-connection-healthy)).

---

## 7. Search the catalogue and link products

### Search

Open **ePromo ▸ Catalogue Search**.

1. **Company channel**: choose the warehouse you're buying for. Only channels linked to a warehouse are listed; each shows as *Company — channel → Warehouse*.
2. **Search**: type a product name, brand or code, for example `pienas`.
3. Click **Search**. Up to 30 matching products appear.

![Choosing the company channel](img/19-catalogue-channel-dropdown.png)

![Search results](img/20-catalogue-results.png)

Each card shows:

![A catalogue card](img/21-catalogue-card.png)

| On the card | Meaning |
|---|---|
| Picture and name | As in the ePromo shop. |
| Code (e.g. `X426959`) | ePromo's item code. |
| **0.74 EUR** | Your price for one selling unit (here one 1 l carton), for this company and address. |
| **0.74 EUR/l** | The same price per kilogram, litre or piece, for comparing pack sizes. |
| **+ 21% PVM** | The VAT rate ePromo charges on it. Prices are without VAT. |
| **Likutis** | Stock at ePromo. |
| **Min. 12.00, kartotinis 12.00** | ePromo sells at least 12, and only in multiples of 12 (a box). No line when the item has no such rule. |
| Badges | **❄ Šaldyta**: frozen. **Šaldoma**: chilled. **Nėra**: currently unavailable. **✓ Mapped**: already linked to an Odoo product. |
| **✓ 12 vnt. in P00001** | How much of the item the open ePromo order for this warehouse already has. |
| **Map** | Link this ePromo item to one of your Odoo products. Hidden once linked. |
| **+ Add 12 vnt. to order** | Adds the item to the open ePromo order for this warehouse: ePromo's minimum the first time, one more step each further click. The item must be linked first. |

### Link an ePromo item to an Odoo product ("Map")

Odoo has to know which of **your** products each ePromo item is: for example, your product *Pienas 3,2 %* is bought as ePromo's *Pienas POLMLEK, 3,2 %, UAT, 1l*. Do this once per product.

1. Click **Map** on the card.
2. In **Odoo product**, pick your product. The other fields are filled in from ePromo.
3. Click **Save**.

![Linking an ePromo item to an Odoo product](img/23-map-dialog-filled.png)

| Field | Meaning |
|---|---|
| **Odoo product** | Your product. Each Odoo product can be linked to one ePromo item. |
| **ePromo item id / SKU** | The ePromo item code sent when ordering. |
| **ePromo title** | ePromo's product name, for reference. |
| **Measure Unit** | ePromo's unit, e.g. *kg* or *vnt.* (for information). |
| **Packaging Amount** | Units per package (for information). |
| **Minimum Quantity** | The least ePromo sells. Nightly restocking never orders less. |
| **Quantity Increment** | ePromo sells only multiples of this. Nightly restocking rounds up to it. |
| **Active** | Untick to stop using this link without deleting it. |

Once linked, the card shows **✓ Mapped**:

![A linked item](img/26-catalogue-mapped-badge.png)

The plugin also adds **ePromo as a vendor** on the product, at the current catalogue price, so Odoo prices ePromo lines by itself:

![ePromo as vendor on the product's Purchase tab](img/41-product-vendor-price.png)

All links are listed under **ePromo ▸ Configuration ▸ Product Mapping**, where you can also edit them or add them by typing the ePromo code:

![Product Mapping](img/27-product-mapping-list.png)

---

## 8. Order from ePromo

### Start an order

**From the catalogue:** click **+ Add … to order** on a linked item. It goes onto the open draft ePromo order for that warehouse; if there is none, a new one is created. A small window says what is on the order now: **Open** opens the order, **OK** closes the window and refreshes the cards, which show it too. You stay in the catalogue, so you can keep adding. Clicking again for the same item raises its line by one of ePromo's steps rather than adding a second line.

![Added from the catalogue](img/22-catalogue-added.png)

**From Purchase:** create a normal *Request for Quotation*:

1. **Vendor**: *ePromo* (or the supplier chosen in [Settings](#epromo-vendor)).
2. **Deliver To**: the receipt operation of a warehouse linked to ePromo, e.g. *Skani picerija – Gedimino pr. 16: Receipts*.
3. Add products that are linked to ePromo items.

As soon as the vendor and the warehouse match, **ePromo channel** and **ePromo credit** appear on the order:

![A new order recognised as an ePromo order](img/42-manual-po-new.png)

All ePromo orders are listed under **ePromo ▸ ePromo Orders (POs)**:

![ePromo orders](img/28-epromo-orders-list.png)

### The order form

![A draft ePromo order](img/29-po-draft.png)

| Field | Meaning |
|---|---|
| **ePromo channel** | The company and address this order goes to, worked out from **Vendor** + **Deliver To**. Empty means the order won't go to ePromo: check the vendor and that the warehouse is linked. |
| **ePromo credit** | The company's credit **balance** (what it owes ePromo now), its **limit** and what is **left**, read live from ePromo. *no limit* means the company has no credit limit. **⚠ BLOCKED** means ePromo won't accept credit orders. *debt-cover %* is the surcharge rate that applies while credit is blocked. |
| Lines | Linked products. Prices are filled in from the ePromo catalogue (net, without VAT). **Taxes** shows each product's Purchase Tax, and Odoo adds the VAT in the totals. |

### Quantities follow ePromo's rules

Many items are sold only from a minimum and in steps, e.g. a can sold by the box of 24. ePromo doesn't round quantities for you, so the order does: when you type a quantity or pick a product on an ePromo order, it's raised to the next amount ePromo sells, and a message says so.

![A quantity raised to ePromo's step](img/43-qty-rule-warning.png)

The rule comes from the item's link (**Minimum Quantity**, **Quantity Increment** in [Product Mapping](#link-an-epromo-item-to-an-odoo-product-map)) and is refreshed from the live catalogue each time you add the item from there. An order that still breaks a rule, for example after an import, isn't sent: **Confirm Order** lists the lines to fix.

### Confirm: review and place the order

Click **Confirm Order**. Odoo asks ePromo for this exact order and shows its answer. **Nothing is ordered yet.**

![The review](img/30-review.png)

| In the review | Meaning |
|---|---|
| **For** | The company and address the order goes to. |
| **Delivery** | The **delivery slot**: date and time window, then its delivery fee (*delivery 5.00 EUR*, without VAT) or *free delivery*. The earliest is pre-selected; click to pick another. |
| **Free delivery** | How much more you'd need for free delivery, or *Free delivery on this order*. |
| **ePromo credit** | The company's credit balance (what it owes ePromo now), its limit, and what is left. |
| **Minimum order** | *OK — … / 50.00 EUR minimum*: ePromo's minimum order per delivery route is met. It shows *0.00 EUR minimum* when another order already covers that route's minimum on the same day. |
| Lines | **ePromo's exact net prices** for these quantities and this delivery address (they can have more decimals than the catalogue's rounded price, and ePromo can price the same product differently for each of your addresses), each product's VAT, and an **ePromo delivery** line with the fee, so the totals are what ePromo will charge. |
| Totals | Untaxed amount, VAT and total, as ePromo will charge them. |
| **Yellow box** | ePromo's own notes on this order, in its words. Either it changed something, e.g. raised a quantity to its selling step or lowered it to the stock (**the lines are already updated**; check them), or it says why it can't accept the order yet, e.g. a delivery group below the minimum. |
| **Red box: Below minimum** | The order is below ePromo's minimum: it says how much to add, and there is no **Place order** button (see below). |
| **Red box: Differs from ePromo** | The VAT doesn't match ePromo's. See [below](#the-epromo-vat-check). |

![Choosing the delivery slot](img/32-review-slots.png)

Then:

- **Place order** places the order on ePromo in the slot you chose and charges your company's credit account. In one go, Odoo:
  1. sends ePromo exactly the lines on this order;
  2. selects your delivery slot;
  3. checks the minimum order;
  4. checks your credit: it stops if credit is **blocked** or if the order is over your **remaining credit** (no check for companies without a limit);
  5. pays with the **credit account** and receives ePromo's order number.
- **Back** closes the review without ordering. The order keeps what the review brought: ePromo's prices, any quantity ePromo changed, the **ePromo delivery** line for your slot, and the slot itself. Change what you need and click **Confirm Order** again. Confirming just to look is safe.

Picking another slot in the review updates the **ePromo delivery** line and the totals to that slot's fee straight away.

If the order is **below ePromo's minimum**, the review says how much to add and has no **Place order** button. Go back, raise quantities or add products, and confirm again:

![Below the minimum](img/31-review-below-minimum.png)

If a check fails when placing, the order is **not** placed and stays a draft, with a message that says why ([section 13](#13-troubleshooting)). If the slot you picked is no longer offered by then, the order goes in the slot ePromo pre-selects, normally the earliest; **Receipt Date** on the placed order (*Other Information* tab) always shows the date ePromo confirmed.

### The ePromo VAT check

The review compares Odoo's VAT and total for the order with ePromo's:

| The order shows | Meaning | What to do |
|---|---|---|
| Nothing | Odoo's VAT and total are ePromo's, or differ by a cent or two from rounding. | Nothing. If rounding differences happen often, check [VAT setup](#vat-setup) steps 2 and 3. |
| Red box: **Differs from ePromo — ePromo: VAT …; this order: VAT …** | A product's Vendor Taxes in Odoo isn't the rate ePromo charges, e.g. a 9% product set to 21%. | Go **Back**, fix the product's **Vendor Taxes** (see the rate on the catalogue card or ePromo's invoice), and confirm again. |

The check runs again with the placed order's figures. If they differ, a note is posted on the order and the red banner shows on it.

When it succeeds:

![The placed order](img/34-po-confirmed.png)

| | Meaning |
|---|---|
| Status **Purchase Order** | Placed with ePromo. |
| **ePromo order** | ePromo's order number, e.g. *ULT00012345*: the number you see in your ePromo account and on its invoices. On an order placed with an older plugin version, click **Get order number** to fill it in. |
| **Vendor Reference** | The same order number, unless you had already typed your own reference there. Odoo copies it onto the bill. |
| **ePromo order link** / **Open ePromo order** | Opens the order in your ePromo account. |
| **ePromo status** / **ePromo payment** | Kept up to date by ePromo (*Processing*, *Partly delivered*, *Delivered*; *Paid*, …) when your Odoo is on a public https address; until then they aren't shown on the order (as in these screenshots, taken on a test Odoo). A note is posted on the order when they change. |
| **Receipt Date** (*Other Information* tab) | The delivery date ePromo confirmed. The incoming receipt is scheduled for that date too. |
| Line prices and quantities | ePromo's final net amounts. The VAT on the lines is unchanged. |
| **ePromo VAT check** | Checked again with the placed order's VAT and total. |
| **ePromo delivery** line | The delivery fee ePromo charged. No line when delivery is free, e.g. above the free-delivery threshold, or when another order already pays for delivery on that day. |
| **Debt-cover surcharge** line | Only if ePromo charged one (when credit is blocked). |

![Lines of the placed order](img/34b-po-confirmed-lines.png)

The order's **Untaxed Amount**, **VAT** and **Total** are the same as ePromo's order (here 62.12 + 13.05 = 75.17 EUR, with a 5.00 EUR delivery fee).

---

## 9. Receive the goods and record the bill

From here everything is standard Odoo.

**Receipt.** Confirming the order created an incoming receipt for the warehouse, scheduled for ePromo's delivery date. Open it with the **Receipt** button on the order, or **Receive Products**. When the goods arrive, check the quantities and click **Validate**.

![The receipt, scheduled for the delivery date](img/35-receipt.png)

![Receipt validated](img/35b-receipt-done.png)

**Bill.** On the order, click **Create Bill**. Products are billed **as received** (Odoo's default *Control Policy: On received quantities*), so validate the receipt first. The **ePromo delivery** and **debt-cover** lines are billed as ordered, since nothing is received for them. The bill takes the lines, prices and **VAT** from the order, and **Reference** shows ePromo's order number. When ePromo's VAT invoice (*PVM sąskaita faktūra*) arrives:

- set the **Bill Date**, and the invoice number as **Reference** if your accounting requires it;
- check that the bill's untaxed amount, VAT and total equal the invoice, then **Post**.

The VAT is then recorded like any supplier's and appears in your VAT return and i.SAF.

![Vendor bill created from the order](img/36-vendor-bill-draft.png)

---

## 10. Automatic nightly restocking

Every night, for each warehouse linked to ePromo, the plugin checks your **reordering rules** and orders what's running low.

### How it decides

For each reordering rule of a linked warehouse:

1. **Forecast** = stock on hand + what's already on its way. A placed ePromo order counts, so nothing is ordered twice.
2. If the forecast is **below the rule's minimum**, it orders up to the rule's **maximum**.
3. The quantity is rounded up to ePromo's **Minimum Quantity** and **Quantity Increment** from the product link. Without them, the rule's *Multiple Quantity* is used.
4. Products **not linked** to an ePromo item are skipped.
5. Products already on an **open draft ePromo order** for that warehouse are skipped, so no duplicates.

All needed products for a warehouse go onto **one** Request for Quotation, priced from the catalogue. What happens next depends on **Auto-confirm nightly RFQs** in [Settings](#native-purchasing):

- **Off**: the RFQ waits for a buyer. Open it, click **Confirm Order**, check the review, and **Place order**.
- **On**: the job asks ePromo for a quote. If ePromo changed no quantities, it places the order in the earliest slot, without the review. Otherwise it leaves the RFQ for a buyer.

If ePromo's catalogue gives no price for a product, the RFQ's chatter names it, and its line stays at 0.00 until **Confirm Order** shows ePromo's price.

### Set up reordering rules

Use Odoo's standard rules: *Inventory ▸ Configuration ▸ Reordering Rules*. For each product you buy from ePromo, set the **warehouse/location**, **Min** and **Max**.

> **Tip:** Odoo 13's own scheduler also works through reordering rules, every night and from *Inventory ▸ Operations ▸ Run Scheduler*, and buys products with the **Buy** route from their vendor, so for these products from ePromo. Whichever runs first creates the RFQ; the other sees the products already on it and doesn't order them again. An RFQ made by Odoo's scheduler isn't placed automatically: open it from **ePromo Orders** and confirm it like any other.

### Example

The kitchen *SPV1* has a rule for flour: min 20, max 100. Stock fell to 10, so 90 kg were needed. ePromo sells this flour in 25 kg bags, so the job ordered **100 kg**, the next amount ePromo sells. Mozzarella, needed 55 and sold in steps of 2.5 kg, stayed **55**, a whole number of steps:

![Order list after the nightly job](img/39-orders-after-nightly.png)

![The RFQ created by the nightly job](img/40-nightly-rfq.png)

### When it runs and how to run it now

The job is a scheduled action, **"ePromo: nightly low-stock reorder (purchase orders)"**, run once a day. To see it or change the time, turn on developer mode and open *Settings ▸ Technical ▸ Automation ▸ Scheduled Actions*:

![Scheduled actions](img/37-scheduled-actions.png)

![The nightly restocking job](img/38-reorder-cron-form.png)

- **Next Execution Date**: when it next runs. Change the time to suit you, e.g. at night after closing.
- **Run Manually**: run it now.

(*ePromo: vacuum OAuth flow states* is housekeeping that clears unfinished sign-in attempts. Leave it on.)

---

## 11. Going live: from the sandbox to production

When everything works in the sandbox, switch the same Odoo to production. Your **product links** and **settings** stay. The **ePromo connection** and the **warehouse links** are set up again, because sandbox and production are separate systems with separate accounts.

**Before you switch**

1. Ask ePromo for a **production `client_id`**. Send the same **Redirect URI** and **Hosted profile URL** as for the sandbox, or new ones if your production Odoo has a different address.
2. Finish or cancel open draft ePromo orders (**ePromo ▸ ePromo Orders (POs)**). They belong to sandbox channels.
3. In **Ordering Contexts**, filter **Bound to a warehouse** and **clear the Warehouse** on every sandbox channel. This makes sure no order can go to a sandbox channel by mistake.
4. If **Auto-confirm nightly RFQs** is on, turn it off for the switch-over.

**Switch**

5. In **Settings**, set **ePromo base URL** to `https://ucp.epromo.lt` and **client_id** to the production one. **Save**, then **Validate settings**. All three lines should be ✓.
6. Click **Reconnect** (or **Reconnect now**) and sign in with your **production** e-PROMO account, as in [section 5](#5-connect-your-epromo-account).
7. On the account page, click **Sync contexts**. Your production companies and addresses appear.
8. Link each production address to its warehouse ([section 6](#6-link-epromo-delivery-addresses-to-your-warehouses)). In **Ordering Contexts**, group by **Warehouse** and check that every warehouse has exactly one channel.

**Check**

9. In **Catalogue Search**, search for a few of your products. Prices should be your production prices, and items still show **✓ Mapped**. If ePromo uses different item codes in production for some products, fix those under **Product Mapping**.
10. On one channel, click **Check credit**.
11. Place one small real order, or confirm with ePromo first if you'd rather not.
12. Turn **Auto-confirm nightly RFQs** back on if you use it.

> To go back to the sandbox for testing later, repeat these steps with the sandbox address and `client_id`. Don't switch back and forth on your production Odoo while people are ordering; use a copy of the database for testing.

---

## 12. Keeping the connection healthy

- **The session renews by itself.** Odoo's access to ePromo lasts an hour at a time and is renewed automatically.
- **One connection serves all your warehouses.** When you work on an order for another warehouse, Odoo switches the connection to that company and address automatically.
- **"Reconnect required".** If ePromo ends the session (for example the password was changed, access was revoked on ePromo, or it wasn't used for a long time), you'll see a red **Reconnect required** badge in Settings and ribbon on the account page. Searching, quoting, ordering and the nightly job stop until then. Click **Reconnect now** and sign in again. Your warehouse links and product links are kept.
- **New company or address at ePromo?** Click **Sync contexts** on the account page, then link it to a warehouse.

---

## 13. Troubleshooting

| Message or symptom | Why | What to do |
|---|---|---|
| *Connect your ePromo account first* | No ePromo account is connected. | [Section 5](#5-connect-your-epromo-account). |
| *Pick a company channel first. If none appear…* | No channel chosen, or none linked to a warehouse. | Choose one, or link an address to a warehouse ([section 6](#6-link-epromo-delivery-addresses-to-your-warehouses)). |
| *Map this item first* | **+ Add … to order** on an item not linked to an Odoo product. | Click **Map** ([section 7](#link-an-epromo-item-to-an-odoo-product-map)). |
| *Bind this channel first* | The channel has no warehouse. | Link it ([section 6](#6-link-epromo-delivery-addresses-to-your-warehouses)). |
| The order has no **ePromo channel** / *This order has no ePromo channel* | Vendor isn't the ePromo vendor, or **Deliver To** isn't a linked warehouse. | Fix the vendor or *Deliver To*, or link the warehouse. |
| *No ePromo-mapped products on this order* | None of the lines are linked to ePromo items. | Link the products. |
| *This company channel needs a one-time consent on ePromo…* | This address wasn't approved at sign-in. | [Approving an address later](#approving-an-address-later). |
| *Below ePromo's minimum order of … — add … more* | Under the minimum for that delivery route. | Add products or raise quantities. |
| *These quantities can't be ordered from ePromo* | A line breaks the item's minimum or selling step, e.g. after an import. The message gives the next valid quantity. | Set the quantities and confirm again. |
| *ePromo changed quantities on this order — not placed* | Between the review and **Place order**, ePromo would now deliver different quantities (stock changed). | **Confirm Order** again: the review shows and applies the change. |
| *Order total … exceeds remaining credit … — not placed* | Not enough credit left. | Lower the order, or contact ePromo about your credit. |
| *ePromo has blocked this channel's credit — order not placed* | ePromo stopped credit orders for this company. | Contact ePromo. **Check credit** shows the status. |
| *ePromo session expired — reconnect the ePromo account* / **Reconnect required** | ePromo ended the session. | **Reconnect now** ([section 12](#12-keeping-the-connection-healthy)). |
| **Differs from ePromo** (red box in the review or banner on the order) | A product's Vendor Taxes in Odoo isn't the rate ePromo charges. | Fix the product's **Vendor Taxes**, then **Confirm Order** again ([VAT check](#the-epromo-vat-check)). |
| **Matches ePromo within rounding** on most orders | Prices kept to 2 decimals, or VAT rounded per line. | [VAT setup](#vat-setup) steps 2 and 3. |
| *Credit info unavailable* on the order | Credit couldn't be read just then. | Reopen the order. If it persists, check the connection in Settings. |
| *Validate settings* shows ✗ *discovery failed* | Odoo can't reach ePromo, or the base URL is wrong. | Check the base URL and your server's internet access. |
| *Validate settings* shows ✗ *profile is not being served* | Your Odoo doesn't answer on its hosted profile URL. | Check **This Odoo public URL**, and that `/.well-known/ucp` reaches Odoo through your proxy. |
| ePromo sign-in says the app or redirect isn't allowed | Your public URL doesn't match what ePromo registered. | Make **This Odoo public URL** identical to what you sent ePromo, or ask for a new `client_id`. |
| The nightly job created nothing | Nothing below its minimum, products not linked, or already on an open RFQ. | Check reordering rules and product links. With developer mode, the server log explains each decision. |

---

## 14. Security and privacy

- **Your ePromo password never reaches Odoo.** You sign in on ePromo's own page; Odoo receives only a session key.
- **No secret is stored for the connector.** It uses the standard secure sign-in for apps (OAuth 2.0 with PKCE).
- **Session keys are visible only to ePromo Managers** in Odoo, and are used by the server only.
- **You can withdraw access at any time**, from your ePromo account or by asking ePromo. Odoo then shows **Reconnect required**.
- **Orders are always explicit.** An ePromo order is placed only when someone clicks **Confirm Order**, or by the nightly job when *Auto-confirm nightly RFQs* is on.

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **Company channel (B2B)** | One of your companies at one delivery address. Ordering and pricing are per channel. |
| **Delivery address (B2C)** | A personal address on your ePromo account. Not used for credit ordering. |
| **Ordering context** | The plugin's name for a company channel or delivery address. |
| **Linking ("binding")** | Connecting a company channel to an Odoo warehouse. |
| **Mapping** | Connecting an Odoo product to an ePromo item. |
| **Credit account** | Your company's ePromo payment-on-account. Orders are charged to it. |
| **Debt-cover surcharge** | A percentage ePromo adds while a company's credit is blocked. |
| **Minimum order** | The lowest order value ePromo accepts for a delivery route. |
| **Delivery slot** | A delivery date and time window offered by ePromo. |
| **RFQ** | Request for Quotation: a draft purchase order. |
| **Net price** | Price without VAT. ePromo's business prices are net. |
| **ePromo VAT check** | The order's comparison of Odoo's VAT and total with ePromo's. |
