# GnuCash query recipes

Run each query through the read-only query command in the Queries section of this skill's `SKILL.md`, passing the values named here with `-v`. Read [`schema.md`](schema.md) before writing a query that goes beyond these recipes.

## Account paths

Account paths in these queries start below the root account, as in `Expenses:Example`. Ask the user for the account when a request does not name one, or list candidate paths first with this query.

List account paths with each account's commodity, filtered by a substring (`-v pattern='Example'`; pass `-v pattern=''` to list every account):

```sql
WITH RECURSIVE path_list AS (
  SELECT c.guid, c.name::text AS path, c.account_type, c.commodity_guid, c.hidden, c.placeholder
  FROM accounts c JOIN accounts r ON r.guid = c.parent_guid
  WHERE r.account_type = 'ROOT' AND r.name = 'Root Account'
  UNION ALL
  SELECT c.guid, p.path || ':' || c.name, c.account_type, c.commodity_guid, c.hidden, c.placeholder
  FROM accounts c JOIN path_list p ON p.guid = c.parent_guid
)
SELECT p.path, p.account_type, cm.namespace, cm.mnemonic, p.hidden, p.placeholder
FROM path_list p
LEFT JOIN commodities cm ON cm.guid = p.commodity_guid
WHERE p.path ILIKE '%' || :'pattern' || '%'
ORDER BY p.path;
```

The transaction and balance queries below start with the same `path_list` CTE.

## Transactions

List an account's transactions over a period, with the other accounts each transaction touches (`-v account_path`, `-v start_date`, `-v end_date`):

```sql
SELECT t.post_date::date, t.description, s.reconcile_state,
       s.quantity_num::numeric / s.quantity_denom AS amount,
       (SELECT string_agg(op.path, ', ' ORDER BY op.path)
        FROM splits o JOIN path_list op ON op.guid = o.account_guid
        WHERE o.tx_guid = t.guid AND o.guid <> s.guid) AS other_accounts,
       t.guid AS tx_guid
FROM transactions t
JOIN splits s ON s.tx_guid = t.guid
JOIN path_list p ON p.guid = s.account_guid
WHERE p.path = :'account_path'
  AND t.post_date::date BETWEEN :'start_date' AND :'end_date'
ORDER BY t.post_date, t.guid;
```

Find transactions by description (`-v pattern='Example Store'`); add a date range when the result is large:

```sql
SELECT t.post_date::date, t.description, p.path, s.quantity_num::numeric / s.quantity_denom AS amount, t.guid AS tx_guid
FROM transactions t
JOIN splits s ON s.tx_guid = t.guid
JOIN path_list p ON p.guid = s.account_guid
WHERE t.description ILIKE '%' || :'pattern' || '%'
ORDER BY t.post_date, t.guid, p.path;
```

## Totals and balances

Quantities are in each account's own commodity. Do not add quantities from accounts with different commodities, and do not sum `value_num` across transactions with different currencies; the path list shows each account's commodity. Expense totals are positive and income totals are negative, following GnuCash's sign convention.

Total an account and its subaccounts by month and commodity, for spending or income trends (`-v account_path`, `-v start_date`, `-v end_date`). Report each commodity's total separately; a subtree can mix, for example, JPY and USD accounts:

```sql
SELECT to_char(t.post_date, 'YYYY-MM') AS month, cm.namespace, cm.mnemonic,
       SUM(s.quantity_num::numeric / s.quantity_denom) AS total
FROM transactions t
JOIN splits s ON s.tx_guid = t.guid
JOIN path_list p ON p.guid = s.account_guid
LEFT JOIN commodities cm ON cm.guid = p.commodity_guid
WHERE (p.path = :'account_path' OR left(p.path, length(:'account_path') + 1) = :'account_path' || ':')
  AND t.post_date::date BETWEEN :'start_date' AND :'end_date'
GROUP BY month, cm.namespace, cm.mnemonic
ORDER BY month, cm.namespace, cm.mnemonic;
```

Show an account's balance as of a date (`-v account_path`, `-v end_date`):

```sql
SELECT SUM(s.quantity_num::numeric / s.quantity_denom) AS balance
FROM transactions t
JOIN splits s ON s.tx_guid = t.guid
JOIN path_list p ON p.guid = s.account_guid
WHERE p.path = :'account_path'
  AND t.post_date::date <= :'end_date';
```

## Commodities

Look up a currency or other commodity by mnemonic (`-v mnemonic='JPY'`) instead of embedding an unverified GUID. Currencies have the namespace `CURRENCY`; securities have their exchange or a user-defined namespace. This query does not need the `path_list` CTE:

```sql
SELECT guid, namespace, mnemonic, fullname, fraction
FROM commodities
WHERE mnemonic = :'mnemonic'
ORDER BY namespace;
```
