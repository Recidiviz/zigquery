# googleapis

`bigquery_v2_discovery.json` is the BigQuery v2 discovery document that
`https://bigquery.googleapis.com/discovery/v1/apis/bigquery/v2/rest` serves, with its keys
sorted. BigQuery orders the keys differently from one request to the next, so sorting them
keeps a refresh a readable diff. The server embeds the file and answers discovery requests with
it (`src/server/discovery.zig`).

Vendored revision: `20261117`.

## Refreshing

```sh
curl -sS https://bigquery.googleapis.com/discovery/v1/apis/bigquery/v2/rest \
    | jq -S . > third_party/googleapis/bigquery_v2_discovery.json
zig build test-server
```

Update the revision above from the document's `revision` field. The tests in
`src/server/discovery.zig` fail if a new revision spells `rootUrl`, `baseUrl` or `mtlsRootUrl`
differently.
