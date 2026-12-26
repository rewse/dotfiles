---
name: agentcore-web-search
description: Use when a task needs a web search, such as checking current events or recent information, confirming facts that may have changed, verifying a claim online, or finding sources and documentation pages, or when the user asks for AgentCore Web Search. Not for crawling a site, mapping a domain, extracting a page, or multi-step research.
---

# AgentCore Web Search

Search the web with the Amazon Bedrock AgentCore Web Search API through the AWS CLI. The `agentcore-websearch` profile assumes an IAM role that can only call `bedrock-agentcore:InvokeWebSearch` in `ap-northeast-1`, so a search never runs under a broader identity.

## Search

```sh
aws bedrock-agentcore invoke-web-search \
  --profile agentcore-websearch --region ap-northeast-1 \
  --web-search-id web-search.v1 \
  --search-query "<query>" --max-results 10 \
  --output json --no-cli-pager \
  --query 'results[].{title:title,url:url,publishedAt:publishedAt,text:text}'
```

- Always pass `--region ap-northeast-1`. `AWS_REGION` overrides a profile's `region`, and agent shells often set it to another Region for Bedrock, where the role is denied.
- Always pass `--max-results`, from 1 to 25. Without it the API returns 25 results, each with a long text extract. Start with 5 to 10.
- Keep `--search-query` to 200 characters or fewer; longer queries fail with a validation error.
- Always pass `--no-cli-pager`, so a long response cannot open a pager and wait for input.
- Every result has `text`; `title`, `url`, and `publishedAt` are absent when the index does not know them.

## Filters

Narrow the results with `--filters`. A root domain also matches its subdomains, each list takes up to 100 domains, and both dates are inclusive RFC 3339 times in UTC.

```sh
aws bedrock-agentcore invoke-web-search \
  --profile agentcore-websearch --region ap-northeast-1 \
  --web-search-id web-search.v1 \
  --search-query "S3 lifecycle rules" --max-results 5 \
  --filters '{"domainFilter":{"include":["docs.aws.amazon.com"]},"publishedDateFilter":{"publishedAfter":"2026-01-01T00:00:00Z"}}' \
  --output json --no-cli-pager \
  --query 'results[].{title:title,url:url,publishedAt:publishedAt,text:text}'
```

Use `exclude` in `domainFilter` to drop domains, and `publishedBefore` to cap the date. To include a whole day as the upper bound, use its last second, such as `2026-01-31T23:59:59Z`.

Pass `--user-location country=<code>` with an ISO 3166-1 alpha-2 code, such as `JP`, when results should reflect one country.

## Citing results

Cite the URL of every result you use in the answer, with its title when the result has one. AWS requires attribution for AgentCore Web Search results. Do not use a result that has no URL, and do not guess a link for it. When no result with a URL remains, search again with `tvly`.

## When to use tvly instead

Switch to `tvly`, reading the `tavily-search` or `tavily-research` skill first, when:

- the profile is missing, as on hosts without AWS credentials: `The config profile (agentcore-websearch) could not be found`;
- credentials cannot be obtained or have expired, such as `Unable to locate credentials`, an `isengardcli` failure, or `ExpiredToken`;
- the call fails with `AccessDeniedException`, a throttling error, or any other error after one retry;
- the task needs crawling a site, mapping a domain, extracting a page, or multi-step research.

## Cost

Each call is one query, billed at $7 per 1,000 queries. Refine a query rather than sending many near-duplicates.
