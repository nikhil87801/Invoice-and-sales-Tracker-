# Invoice Software for Small Traders

A simple desktop invoice and sales tracking app for a small trading business, written in pure Python (Tkinter + SQLite). No installs needed.

## Features

- **Invoicing**: pick items, auto-filled rates, quantity, optional 13% VAT, auto or editable invoice number, today's date with an editable date field.
- **Two invoice types**: *With PAN* (choose a company from the saved list) or *By name only* (no PAN needed). Both are saved as records.
- **Printable invoices**: clean A4 layout with company details, bill-to, departure location, amount in words and signature lines. Print or save as PDF from the browser.
- **Admin panel (password protected)**: add, edit and delete items and rates, manage companies with PAN numbers, change the admin password.
- **One-time rate change**: a selling rate can be changed once per invoice line without opening the admin panel. The real item price never changes.
- **Fresh screen after every sale**: the form clears itself, ready for the next customer. Shortcuts: `Ctrl+N` new invoice, `Ctrl+S` save & preview, `Ctrl+P` save & print, `Del` remove a line. Today's invoice count and total show in the header.
- **Reset sales (admin only)**: clears all invoices and sales history to start fresh. Items, rates and companies are kept, a database backup is saved in `backups/`, old invoice pages go to an archive folder, and numbering restarts.
- **Sales report**: sortable by any column, with filters for item, date range and PAN/Name invoices.
  - *By item* summary (total qty, average, lowest and highest rate, amount)
  - *Rate summary* (quantity x rate per item)
  - *Every sale* list
  - Print any view; the rate summary prints as a "Sale Summary" sheet with one column per item.

## Requirements

- Python 3.8 or newer
- Tkinter (included with Python on Windows and macOS; on Linux run `sudo apt install python3-tk`)

## Run

```
python invoice_app.py
```

Mac/Linux: `python3 invoice_app.py`

## First-time setup

1. Copy `config_example.py` to `config.py` and enter your company details (`COMPANY`, `PHONE`, `EMAIL`, `PAN`, `ADDRESS`, `DEFAULT_DEPARTURE`, `INVOICE_PREFIX`, `VAT_RATE`). `config.py` stays on your computer and is never uploaded to GitHub.
2. Start the app. The default admin password is `admin123`. **Change it right away** in Admin Panel > Change Password.
3. Add your items and companies in the Admin Panel, then start billing.

## Where data is stored

- `invoice_data.db` - SQLite database (items, companies, invoices, sales, hashed admin password)
- `invoices/` - generated invoice pages
- `invoices/reports/` - printed sales reports
- `backups/` - database backups made before a sales reset

These are created automatically next to the script. Do not commit them (see `.gitignore`).

## Build a Windows .exe (optional)

```
pip install pyinstaller
pyinstaller --onefile --windowed invoice_app.py
```

The `.exe` appears in the `dist` folder and saves its data next to itself.

**macOS:** install Python from python.org (it includes Tkinter; with Homebrew run `brew install python-tk`), then `python3 invoice_app.py`. Packaged with `pyinstaller --windowed invoice_app.py`, the app stores its data in `~/Documents/InvoiceData`.

## License

Personal / small business use. Add a license of your choice before sharing publicly.
