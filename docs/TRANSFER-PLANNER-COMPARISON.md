# Retail transfer planner comparison

[RetailAgent AI](https://github.com/kefyusuf/retailagent-ai) is a companion
engineering project. RetailOps stays the end-to-end demo and owns its own
transfer rules. This note compares proposal calculations; it does not
change the production code, approval flow, or mock ERP contract.

## Baselines

- [RetailOps calculation](https://github.com/kefyusuf/retailops/blob/17498c2773e4787c31b4425bff8fffba3a0acad3/apps/api/src/retailops/domain/calculations.py):
  one source and one target, seven completed days, same region, 50-unit cap.
- [RetailAgent AI planner](https://github.com/kefyusuf/retailagent-ai/blob/47b0f36d336638e34602440280fe9c760b3ccd7f/src/retailagent/domain/transfer_planner.py):
  one receiver and potentially multiple donors, 14 completed days for its
  seven-day projection, directed routes and policy-bound region exceptions.

The [nine synthetic scenarios](../tests/unit/test_transfer_comparison.py) use
one SKU and one donor so the decisions are comparable. The baseline sets
the donor at 100 available units and the target at 2, with 4 sales units per
day in both windows. Both stores are in scope. For RetailAgent AI the
comparison policy uses a five-unit minimum and seven-day donor coverage,
with a 200-unit route and one-day lead time unless the scenario overrides
them.

## Observed outcomes

Both pinned domain implementations were executed locally with Python 3.13.5.
Quantities are proposed, not executed. A no-transfer result has no suggested
quantity in RetailOps and zero allocated units in RetailAgent AI; missing
history is distinct from known zero demand.

| Shared scenario | RetailOps | RetailAgent AI |
| --- | --- | --- |
| Steady demand | 26 units | 26 units |
| Donor at its reserve floor (28 units available) | No transfer: source reserve | No feasible allocation |
| Route capacity of 10 | 26 units | 10 units; 16 remain at risk |
| Route lead time of 7 days | 26 units | No feasible allocation within horizon |
| Missing day 14, recent 7 days complete | 26 units | Insufficient history |
| Missing day 7, inside both windows | Insufficient evidence | Insufficient history |
| Recent daily demand rises from 0 to 4 | 26 units | 12 units |
| Cross-region route with explicit directed permission | No transfer: cross-region | 26 units |
| Demand of 20 daily, 500 in source and 0 in target | 50 units | 140 units |

The focused RetailOps test calls the existing sales-window selector and
planner; it runs without a second repository, live model or database:

```sh
uv run --locked pytest tests/unit/test_transfer_comparison.py -q
```

For a reference replay, use the pinned RetailAgent AI checkout: map each
synthetic daily row to its `DailySales`, set `on_hand` to available units and
`reserved` to zero, and pass one donor, one directed route and the comparison
policy above to `plan_transfer`. Read the outcome, total allocated units and
remaining risk from its proposal. This replay is not a RetailOps CI gate.

## Recommendation

Treat these differences as policy choices, not parity bugs. If RetailOps
needs a first behavior change, specify route capacity separately: agree
on the source of capacity and behavior when no route is known before
changing the domain contract. Keep the seven-day input window, 50-unit cap,
same-region policy, and request-only mock ERP semantics until each is
explicitly reconsidered. Do not copy the second planner or add a runtime
dependency between repositories.
