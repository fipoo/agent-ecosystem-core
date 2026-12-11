# API contracts

| Method/path | Request | Response | Errors |
|---|---|---|---|
| GET `/api/items` | none | 200 `{items:[{id:int,name:string,quantity:int}]}` | 404 unknown path; 500 storage failure |
| POST `/api/items` | JSON `{name:string,quantity:int}` | 201 `{id,name,quantity}` | 400 invalid fields/JSON; 413 body >4096 bytes; 500 storage failure |
| DELETE `/api/items/{id}` | decimal ID | 200 `{deleted:id}` | 400 invalid ID; 404 missing row; 500 storage failure |

Same-origin only; no authentication because it is loopback demo only. Content type JSON. No external API or compatibility guarantee.
