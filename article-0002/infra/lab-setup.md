# Lab setup (synthetic HFT path on AWS)

This lab does **not** connect to a live exchange. It measures **infrastructure** contribution to tick-to-trade time on EC2.

## Regions and placement

Pick one Region close to your reviewers’ location. Document it in Table 4 of the article.

| Stack | Name | Intent |
| --- | --- | --- |
| A | Same AZ, cluster placement group, ENA enabled | Best-effort AWS colocation inside one AZ |
| B | Same AZ, no placement group, default ENA | Common “lift-and-shift” baseline |
| C | Two AZs, client in AZ-a, feed handler in AZ-b | Shows cross-AZ tax on strategy |

## Instance profile (hold constant across stacks)

- **Feed handler:** `c7gn.xlarge` (or `c6in.xlarge` if `c7gn` unavailable) — compute-heavy, enhanced network.
- **Strategy + mock gateway:** same type as feed handler for fair CPU.
- **OS:** Amazon Linux 2023, kernel from latest SSM parameter at deploy time.

## Network

- One VPC, /16, no NAT Gateway on the measurement path (use VPC endpoints for SSM and CloudWatch only).
- Security groups: allow TCP 5000 (synthetic feed), TCP 5001 (mock order ACK) only between SGs.
- **Disable** TSO/GRO on measurement NICs during runs (`ethtool -K eth0 tso off gro off`) and record that in Table 6.

## Time sync

Install `chrony`, point to Amazon Time Sync Service (`169.254.169.123`). Before harness runs, verify offset `< 100 µs` with `chronyc tracking`.

## Cost guardrails

- Run lab ≤ 4 hours.
- Use On-Demand, not Capacity Blocks, unless you own a block already.
- Tear down with the cleanup table in the article.