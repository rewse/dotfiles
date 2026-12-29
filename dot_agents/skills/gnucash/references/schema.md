# GnuCash PostgreSQL schema reference

Use these fields when querying accounts and transactions or generating SQL that writes them. GnuCash defines its string columns as `varchar`, while recursive path concatenation produces PostgreSQL `text`.

## Fields

### transactions

| Field | Type | Use |
|---|---|---|
| `guid` | `char(32)` | Transaction identifier |
| `currency_guid` | `char(32)` | Transaction currency |
| `num` | `varchar(2048)` | Transaction number, usually empty |
| `post_date` | `timestamp` | Statement date and sort time |
| `enter_date` | `timestamp` | Insert time |
| `description` | `varchar(2048)` | English description or NULL |

### splits

| Field | Type | Use |
|---|---|---|
| `guid` | `char(32)` | Split identifier |
| `tx_guid` | `char(32)` | Parent transaction |
| `account_guid` | `char(32)` | GnuCash account |
| `memo` | `varchar(2048)` | Split memo, usually empty |
| `action` | `varchar(2048)` | Split action, usually empty |
| `reconcile_state` | `varchar(1)` | `c` for statement-cleared, `n` for unverified, `y` for reconciled |
| `reconcile_date` | `timestamp` | NULL until reconciliation supplies a date |
| `value_num`, `value_denom` | `bigint` | Amount in transaction currency |
| `quantity_num`, `quantity_denom` | `bigint` | Amount or quantity in the account commodity |
| `lot_guid` | `char(32)` | Lot identifier when used, otherwise NULL |

### accounts

| Field | Type | Use |
|---|---|---|
| `guid` | `char(32)` | Account identifier |
| `name` | `varchar(2048)` | Account name |
| `parent_guid` | `char(32)` | Parent used to build a full path |
| `account_type` | `varchar(2048)` | Account type, such as `ASSET`, `EXPENSE`, or `ROOT` for a root account |
| `commodity_guid` | `char(32)` | Account commodity |
| `hidden`, `placeholder` | `integer` | Identify accounts that do not take postings |

### commodities and prices

| Table | Fields used |
|---|---|
| `commodities` | `guid`, `namespace`, `mnemonic`, `fraction` |
| `prices` | `guid`, `commodity_guid`, `currency_guid`, `date`, `source`, `type`, `value_num`, `value_denom` |

### slots

| Field | Type | Use |
|---|---|---|
| `id` | `integer` | Slot row identifier |
| `obj_guid` | `varchar(32)` | Owning object, such as a transaction or split |
| `name` | `varchar(4096)` | Key, such as `notes`, `date-posted`, or `sched-xaction` |
| `slot_type` | `integer` | Value type; `9` (frame) and `8` (list) are containers whose child slots have `obj_guid` equal to their `guid_val` |
| `guid_val` | `varchar(32)` | GUID value, or the child-slot key of a frame or list |

GnuCash deletes an object's slots, including the children of frames and lists, together with the object; raw SQL deletes must do the same.

## GUIDs

Generate a 32-character lowercase hexadecimal GUID without hyphens:

```python
import uuid

guid = uuid.uuid4().hex
```

## Values and quantities

Store each rational number as `num / denom`. JPY normally uses denominator `1`; USD normally uses denominator `100`. `value` is in the transaction currency, while `quantity` is in the account commodity. They differ when a foreign-currency transaction touches an account in another commodity.

Sum account balances with `quantity`, dividing each split by its own denominator, as the balance query in [`queries.md`](queries.md) does. Do not sum raw `value_num` values across transactions with different currencies or denominators.

## Transactions

Create one transaction and at least two balancing splits. Use `c` on every split when the transaction has been verified against a statement:

```sql
INSERT INTO transactions (guid, currency_guid, num, post_date, enter_date, description)
VALUES ('tx_guid', 'a77d4ee821e04f02bb7429e437c645e4', '', '2026-02-01 00:00:01', NOW(), 'Train fare');

INSERT INTO splits (guid, tx_guid, account_guid, memo, action, reconcile_state, reconcile_date, value_num, value_denom, quantity_num, quantity_denom, lot_guid)
VALUES
  ('split1_guid', 'tx_guid', 'suica_guid', '', '', 'c', NULL, -500, 1, -500, 1, NULL),
  ('split2_guid', 'tx_guid', 'transport_guid', '', '', 'c', NULL, 500, 1, 500, 1, NULL);
```

Use `n` for a generic transaction that has not been checked against a statement:

```sql
INSERT INTO splits (guid, tx_guid, account_guid, memo, action, reconcile_state, reconcile_date, value_num, value_denom, quantity_num, quantity_denom, lot_guid)
VALUES
  ('split1_guid', 'tx_guid', 'asset_guid', '', '', 'n', NULL, -1000, 1, -1000, 1, NULL),
  ('split2_guid', 'tx_guid', 'expense_guid', '', '', 'n', NULL, 1000, 1, 1000, 1, NULL);
```

Include a time in `post_date`. When statement rows lack times, assign stable row-index times so same-day rows retain their source order.

## Account paths and commodities

GnuCash stores only each account's own name, so a full path such as `Expenses:Example` comes from a recursive query over `parent_guid`. Cast the seed path to `text`, because `accounts.name` is `varchar(2048)` and concatenation returns `text`. The book has two roots of type `ROOT`: `Root Account`, which holds the real accounts, and `Template Root`, which holds scheduled-transaction templates. Resolve an account's commodity through `accounts.commodity_guid`, and a transaction's currency through `transactions.currency_guid`; never embed a commodity or currency GUID without looking it up.

The path, currency, and commodity queries are in [`queries.md`](queries.md).

## References

- <https://wiki.gnucash.org/wiki/GnuCash_SQL_Examples>
- <https://wiki.gnucash.org/wiki/SQL>
