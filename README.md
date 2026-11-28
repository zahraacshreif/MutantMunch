# Mutant Munch

CSC490 Phase IV software implementation. Mutant Munch is a restaurant ordering application with a customer website and separate kitchen, delivery, manager, and administrator screens. It uses the team’s Phase III specification and the original menu of ten dishes and ten drinks.

## Run the application

Use Python 3.10 or later. On Windows, double-click **Start_Mutant_Munch.bat**, then visit [http://127.0.0.1:8000](http://127.0.0.1:8000) when the console says the site is running. Keep the console open. To start from a terminal on any platform, use the command below.

 The application uses the Python standard library, SQLite, and plain HTML, CSS, and JavaScript. No package installation is required.

```bash
cd mutant-munch
python app.py --demo
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). On first launch, the application creates `mutant_munch.sqlite3` next to `app.py`. Subsequent runs reuse that database. Set the `MUNCH_DB` environment variable to a different file path to start a separate database. Use `--port 8080` if port 8000 is in use. Stop the server with Ctrl+C.

To run locally over HTTPS, supply a certificate and private key trusted by the browser.

```bash
python app.py --demo --cert localhost.pem --key localhost-key.pem
```

### Demonstration accounts

| Role | Login | Password |
|---|---|---|
| Customer | 70 123 456 | `Munch#2026` |
| Second customer | 71 654 321 | `Beast!789` |
| Kitchen | chef.rami | `Kitchen#01` |
| Delivery | driver.sami | `Deliver#01` |
| Manager | manager.nour | `Manage#01` |
| Administrator | admin.hadi | `Admin#01` |

These are fictional test accounts from the specification. The bind address defaults to loopback for local use.

To update an earlier local build, stop it and copy its `mutant_munch.sqlite3` into this version’s extracted folder before starting. The application installs the new menu once. It retires the old sample entries that have no match in the original menu, preserving existing accounts and order history. A cart with retired sample items needs those items removed before checkout.

The original PDF supplies menu names, prices, descriptions, and ingredients. The site’s allergen notes are based on those ingredients because the PDF does not include a complete allergen specification.

## Demonstrate a complete order

1. Sign in as the first customer. Add Swamp Beast Spaghetti and Toxic Elixir. Open **Cart** and review the address and payment method.
2. Select cash on delivery, enter **40.00**, review the **32.00** total and **8.00** change, and confirm. Try **Edit order** in **My orders** before the kitchen accepts it. The same order appears in the kitchen queue after an edit.
3. Sign out and sign in as the kitchen user. Accept the ticket and mark it complete. The application assigns the order to an active driver.
4. Sign in as the driver. Mark the order out for delivery. **Share current location** uses browser geolocation when permission is granted. Mark it delivered and confirm cash collection and return of change.
5. Sign back in as the customer. Open **My orders** and review one of the delivered dishes. The review appears on the public menu.
6. To exercise online checkout, place another order and choose **Online payment (sandbox)**. Select a simulated approval or decline. Only approved payments create an order and kitchen ticket. A change to the amount on a paid order opens a new sandbox approval screen while the ticket is still waiting.
7. Use the manager views to edit a dish, hide it, or manage a coupon. Use the administrator views to create or deactivate a staff account and inspect the audit log.

The Phase III discount code `MUTANT10` is seeded with its specified expiry of 31 December 2026. To demonstrate after that date, extend its expiry using the manager account.

## Implementation map

| Phase III requirements | Code and behavior |
|---|---|
| FR-01–02, FR-32 | Registration, account storage, password hashing, session authentication |
| FR-03–08, FR-24 | Menu images, descriptions, prices, ingredients, allergens, manager edits and availability |
| FR-09–11, FR-13–14, FR-27–29 | Persistent cart, reviewed checkout, atomic order and ticket creation, pre-acceptance changes and cancellation |
| FR-15–16, FR-35 | Coupon validation, discount calculation, manager creation and deactivation |
| FR-17–21 | Simulated online approval or decline, cash due and change calculation |
| FR-22–23, FR-33–34 | Order status, ETA, ticket acceptance and completion timestamps, assigned delivery and GPS updates |
| FR-30–31 | Delivered-item reviews restricted to the purchasing customer, public menu reviews |
| FR-12, FR-25–26 | Administrator activity log, staff account management and server-side authorization |

`app.py` handles HTTP, static files, and the JSON API. `service.py` implements business rules, `store.py` owns schema and database transactions, and `delivery.py` owns driver assignment and ETA updates. `static/` contains the responsive client and artwork. The logo comes from the project specification.

## Demonstration scope

- Online checkout is implemented as a local simulator. It stores synthetic payment tokens and does not process real payments. Refunds and changes to paid totals are simulated.
- Order activity appears in the tracking screen. External SMS and email delivery are outside this build.
- The GPS-based ETA is a demonstration estimate for the Beirut service area, using a fixed reference point and approximate speed. There is no routing or address geocoding service.
- The application can serve HTTPS when certificate files are supplied. Coursework verification used a local HTTP instance.
- HTTP integration verification exercised authorization, account creation, cash and simulated online checkout, early edits, post-acceptance restrictions, delivery, reviews, manager actions, audit entries, and concurrent checkout retries. This verification covers a subset of the 78 Phase III test cases.

For the Phase IV submission, the team’s GitHub repository URL and OpenProject export must come from the team’s actual repository and board. Team commits, pull requests, issue history, and task assignments should reflect actual contributions.
