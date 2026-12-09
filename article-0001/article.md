![cover 16x9](figures/cover-16x9.jpg)

# Why a 500-record AWS Kinesis batch loses 499 records without a final flush

## Opening

I lost 499 ticks at count 500 with flush off. The book held 4999 ticks. Eight workers each stopped at seq 4499.

![Count 500 drops 499 of 4999. Count 400 drops 0 of 4800.](figures/01-opening.svg)

The same count on a book of 5000 lost 0 ticks. Last seq on that run was 4999. Count 500 divides 5000, and it does not divide 4999.

Count 400 on a book of 4800 lost 0 of 4800. That count is under the cap, and 4800 divides 400. Count 400 on the 5000-tick book lost 200 of 5000. A count under the cap was safe only when it divided the book.

Flush put the tail back. The 4999 retest kept 4999, and last seq was 4998. The 5000 retest at count 400 kept 5000 and returned OK.

The loss equals the tail. I ran that rule on the batch path with 8 workers. The PutRecords docs state the 500 cap. They do not state this tail.

Pass 2 is the headline pass among 3 passes. TCP p99 on that pass was 229200 ns. HTTP p99 was 449800 ns, and the flush batch p99 was 24066100 ns.

I would flush every count. I would not ship count 500 just because it is the cap. I would not ship count 400 with flush left off.

This process spent 0 USD and made 0 AWS API calls. The us-east-1 list price for one idle hour of the template is 0.226548 USD. That list price is not a measured bill.

TCP, HTTP, and the flushed batch each delivered 5000 ticks. The grid is the loss result. Counts 1, 100, and 500 also lost 0 on the 5000-tick book when flush was off.

I ran the lab on Windows with Python 3.14.2. The host was not an Amazon EC2 instance. Replay of the stored samples locks these ns. The matrix command locks the missing counts.

I ran three passes before the count sweep. Pass 2 is the row I quote. The book grid ran after that sweep, on this same host.

| Book | Count | Flush | Missing | Scope |
| --- | ---: | --- | ---: | --- |
| 4999 | 500 | off | **499** | Cap, and not a divisor |
| 5000 | 500 | off | 0 | Cap divides this book |
| 4800 | 400 | off | **0** | Under the cap, and a divisor |
| 5000 | 400 | off | 200 | Under the cap, remainder 200 |
| 4999 | 500 | on | 0 | Flush retest, alarm OK |

Count 500 lost 499 of 4999 when flush was off, and it lost 0 of 5000. Count 400 lost 0 of 4800 and lost 200 of 5000. The flush retest on 4999 lost 0, and TCP still has the short p99, at 229200 ns on pass 2.

## Quick conclusion

Flush a count, or pick a count that divides the book. Count 500 lost 499 of 4999 with flush off. Count 400 lost 0 of 4800. The cap is not the safety rule.

Ship TCP when one tick must reach 8 local workers quickly. On pass 2 its p99 was 229200 ns, with 0 ticks lost. The production reader kept all 5000 and the alarm stayed OK.

The HTTP path also delivered 5000 ticks with 0 rejects. Its pass 2 p99 was 449800 ns. That is 96.2 percent above the TCP p99.

Do not read the batch drain as a Kinesis shard rate. Pass 2 flush drain was 186939.6 ticks per second. That is 186.9 times the published cap of 1000 records per second.

The list price of one idle hour is 0.226548 USD. One book of 5000 secret reads lists at 0.025000 USD. The PUT units for that book list at 0.000070 USD.

| Path | Median nanoseconds | p99 nanoseconds | Missing | p99 vs TCP |
| --- | ---: | ---: | ---: | --- |
| TCP | **153400** | **229200** | 0 | 0 percent |
| HTTP HMAC | 390500 | 449800 | 0 | 96.2 percent |
| Batch flush | 23329100 | 24066100 | 0 | 10400.0 percent |

TCP is the best residence on this host, by a pass 2 p99 of 229200 ns. The loss result sits in the opening table. Flush removed both holes, and the batch p99 stays 10400.0 percent above TCP.

## What You Will Build

You can rebuild the locked run from this folder. Three Python paths share one book of 5000 ticks. Replay reads the stored samples and checks the article.

![Account template in the AWS architecture style. The stack was not created.](figures/suggested-what-you-will-build.svg)

Amazon VPC holds `10.30.0.0/16`. Two private subnets sit in that VPC. Neither subnet maps a public address.

Amazon EC2 is the priced host, type c7i.xlarge, and I did not launch it. Elastic Load Balancing is an internal network load balancer on TCP 9000. I call that balancer the NLB, and I did not create it.

Amazon Kinesis Data Streams is one shard. The timed path used local queues and the PutRecords count cap. AWS Lambda is the HTTP shape, and the handler reads AWS Secrets Manager on every invoke.

Amazon API Gateway fronts that function with `POST /ticks` and AWS_IAM. AWS IAM has two roles. Neither role allows kinesis:PutRecords.

Amazon S3 is the capture bucket, with a gateway endpoint whose list price is 0 USD. AWS PrivateLink is the logs interface endpoint in one Availability Zone. Amazon CloudWatch holds the alarm, and AWS CloudFormation is the template I did not deploy.

The production reader keeps a tick only when that tick arrived. A gap of 1 or more raises ALARM. Flush is the rollback.

T1 is book 4999 at count 500 with flush off. T2 is book 4800 at count 400 with flush off. T3 is the three timed passes. T4 is the book grid. T5 is the 16-tick probe. T6 is one worker against eight. T7 is eight bad calls. T8 is the list-price hour.

![Measured book beside the template, with test points T1 to T8](figures/02-architecture.svg)

| Piece | Service | Input | Output | Lab config |
| --- | --- | --- | --- | --- |
| TCP path | Amazon EC2, Elastic Load Balancing | 20 byte record | Read stamp | 8 localhost sockets, not launched |
| Batch path | Amazon Kinesis Data Streams | JSON count | Parse stamp | Local queues, cap check at 500 |
| HTTP path | Amazon API Gateway, AWS Lambda | POST /ticks | HTTP 204 or 401 | HMAC on, 8 rejects measured |
| Secret | AWS Secrets Manager | Generated secret | GetSecretValue | Fetched in the handler, not called |
| Network | Amazon VPC, AWS PrivateLink | CIDR 10.30.0.0/16 | Private subnets, one logs endpoint | No public address |
| Access | AWS IAM | Two role trusts | s3, logs, secret read | No kinesis:PutRecords |
| Store | Amazon S3 | Key prefix results/* | Object | PUT not run, AES256 |
| Alarm | Amazon CloudWatch | Missing ticks | ALARM or OK | Threshold 1, evaluated here |
| Deploy | AWS CloudFormation | template file | Stack | 29 resources, stack not created |

The TCP row is the one I would build when residence matters. It won by a pass 2 p99 of 229200 ns against 449800 and 24066100. That rank is local, on one Windows host, and replay can recompute it.

## Design choices

I compared TCP, HTTP, and four counts on one book of 5000 ticks. I then ran the book grid at 8 workers. The counts on the first book were 1, 100, 400, and 500. Each of those counts ran with flush on and with flush off.

![The 500 cap loses 499 when the book is 4999](figures/03-comparison.svg)

I rejected count 500 with flush off as a general rule. On a book of 4999 it delivered 4500 and stopped at seq 4499. The missing 499 ticks start at seq 4500. The reader raised ALARM.

I rejected the idea that staying under the 500 cap is safer. Count 400 on a book of 4800 delivered 4800 and lost 0 of 4800. Count 400 on 5000 ticks lost 200 of 5000. The divisor kept the ticks, and the cap did not.

I rejected count 1 as the hot path even though it lost 0. Flush-on p99 was 135070400 ns. Flush-off p99 on the later call was 145927700 ns. A dump per tick fell behind.

I rejected the flush batch as the hot path for residence. Pass 2 median was 23329100 ns. TCP median on that pass was 153400 ns.

The batch still drains faster than TCP. Pass 2 batch drain was 186939.6 ticks per second. TCP drain was 6209.6. Use the batch only when the reader can wait.

I rejected HTTP as the hot path for the same residence reason. Pass 2 p99 was 449800 ns, which is 96.2 percent above 229200. HMAC rejects on the healthy passes stayed at 0.

I kept HTTP as the signed control. Eight bad signatures each got status 401. The bytes of a good tick stayed intact.

I rejected a claim about NLB latency. The NLB exists only in the template, so its hop time is MISSING. The TCP number is 8 localhost sockets.

I rejected a claim that 186939.6 ticks per second is a shard rate. One shard allows 1000 records per second or 1 MB per second. This drain is 186.9 times the record cap and 5.6 times the byte cap.

That flush window is 26746600 ns. One shard can take 26 records in it. One shard would reject the other 4974. Byte slots in that window are 891, so the record rate binds first.

I then paced 5000 ticks at 1000 per second. Median wait was 2499071300 ns. p99 was 4949483300 ns. The fast flush is the rate one shard will not take.

I rejected eight Amazon EC2 instances as the measured width. The 8 workers are threads. A later call with 1 worker put TCP p99 at 54500 ns.

I rejected a live venue. Egress is TCP 443 inside the VPC only. No order socket leaves this process.

Width is a real choice. One TCP worker was much faster than eight. I still ship eight when eight readers must see the tick, and I show what that width costs.

The sweep rates use the pass 2 TCP p99 as the base. The sweep ran later, on this same host and this same book. I say that so the table is not a second lab.

| Path | p99 nanoseconds | vs TCP | Cost USD | Complexity | Security in the lab | Scale | Limit |
| --- | ---: | --- | ---: | --- | --- | --- | --- |
| TCP | **229200** | 0 percent | 0 | 8 sockets | Private VPC rule in template | 1 host, 8 threads | One machine |
| HTTP HMAC | 449800 | 96.2 percent | 0 | Sign plus HTTP | Local HMAC, AWS_IAM, 8 times 401 | 8 keep-alive posts | Not a Lambda invoke |
| Count 100 off | 24437600 | 10562.1 percent | 0 | Count of 100 | No signature on the batch | 8 queues | 0 missing |
| Count 400 off | 23416700 | 10116.7 percent | 0 | Count of 400 | Same gap | Same 8 workers | **200 lost on book 5000** |
| Count 500 off | 24620000 | 10641.7 percent | 0 | The record cap | Same gap | Same 8 workers | 0 on book 5000, 499 on 4999 |
| Count 1 on | 135070400 | 58831.2 percent | 0 | One dump per tick | Same gap | Same 8 workers | Slow and lossless |

TCP is the choice for a short wait, by a p99 of 229200 ns on pass 2. On a book of 5000, count 500 and count 100 keep every tick with flush off, and count 400 does not. On a book of 4999, count 500 loses 499 of 4999 unless you flush.

## Implementation

The book is deterministic. Tick seq has price seq and quantity 1. Every path and the production reader see that same pair.

```python
def record(seq: int) -> dict:
    return {"px": seq, "qty": 1, "seq": seq}
```

The reader keeps the tick only when the row matches. A broken price raises. Missing seq values get no keep.

```python
row = record(seq)
if row["px"] != seq or row["qty"] != 1:
    raise RuntimeError(f"strategy rejected a broken book row at seq {seq}")
return "keep"
```

The TCP record is one struct in little endian layout. Q is an unsigned 64 bit seq. q is a signed 64 bit price. I is an unsigned 32 bit quantity.

```python
STRUCT = struct.Struct("<QqI")
```

That layout is 8 plus 8 plus 4 bytes. Each tick is 20 bytes on the wire. The reader uses that size for every read. A short read cannot pass as a full tick.

I set the born time before the path does its work. TCP packs the struct after that stamp. HTTP signs the body after that stamp. The sample is completion minus born.

Completion means the last of the workers has the tick. TCP stores one stamp per worker, then takes the max. HTTP uses the stamp after the last response comes back.

A negative sample raises. I use perf_counter_ns for each tick. I do not use wall clock for a single tick. Wall time is only the pass loop.

TCP listens on 127.0.0.1 at port 0. The kernel picks the port. The clients connect before the timed loop. Connect time stays outside the samples.

Each published 5000-tick socket sets TCP_NODELAY. Nagle would hold a small write while it waits for more data. A 20 byte tick is small, so the long run turns that hold off.

```python
client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
```

I also ran a 16-tick probe with Nagle left on. That probe is not the 5000-tick headline. Its p99 values were 279800 ns with NODELAY and 281500 ns with Nagle on.

Workers come from the threading module. Each TCP worker reads 20 bytes, then unpacks. I stamp the tick at unpack time.

The batch path stamps born when the tick is appended. The tick then sits in the pending list. At the count, deliver dumps JSON once, and each queue receives the same bytes.

```python
if len(pending) == batch:
    deliver()
if flush:
    deliver()
```

The tail formula is the book minus the full counts. For 5000 and 400, that tail is 200. For 5000 and 500, that tail is 0. For 5000 and 100, that tail is 0.

```python
return ticks - (ticks // batch) * batch
```

With flush off, deliver never runs for a nonzero tail. The workers then read None and exit. The loss is absence, and dupes stay at 0.

With flush on, deliver runs once more after the loop. The tail becomes a short batch. I read loop time after the workers join.

The PutRecords API allows 500 records in one request. Each record may reach 10 MiB, and the whole request may reach 10 MiB, including the partition key. A new stream still defaults to 1 MiB per record. This template does not raise that cap.

Seq 4999 canonical JSON is 30 bytes. The lab partition key is 4 bytes. Five hundred of those records are 17000 bytes. That size is under the 10 MiB request cap, so the record count binds first.

A 30000-byte record binds on request bytes instead. The API count at that size is 349. I did not time that wide record. The unit test locks the branch.

One shard allows 1000 records per second or 1 MB per second. I divide the measured drain by those caps. Pass 2 flush drain of 186939.6 ticks per second is 186.9 times the record cap. At 30 bytes each, the byte rate is 5.6 times 1 MB per second.

Shard math uses the 30-byte blob, not the 4-byte key. I multiply the drain by 30. I then divide by 1000000, the 1 MB cap from the API text. The record cap is 1000, and it binds first for this small tick.

17000 bytes sits under the 10 MiB request cap. The record count of 500 binds first for this tick. The default 1 MiB record size also stays idle, because each tick is 30 bytes.

A 30000-byte blob plus the 4-byte key is 30004 bytes. Five hundred of those are 15002000 bytes, over the 10 MiB request cap. The cap fits 349 records. The batch path lost 51 of 400 when the legal count was 349 and flush was off. Flush on then kept 400.

The gap check is strict. A full book must end on its last seq. Missing ticks must form a suffix. A hole in the middle would raise.

On the 5000-tick book at count 400, the drop suffix starts at seq 4800. On the 4999-tick book at count 500, it starts at seq 4500. The reader does not invent a keep for those seq values. It counts only ticks that arrived.

I keep the pass order fixed. I warm each shape with 400 ticks. Then I run TCP, the flush batch, and HTTP. I do that three times. The drop runs after those passes, and the sweep runs after the drop.

Each healthy pass must deliver 5000 ticks. I check dupes and HTTP rejects before I store the row. A bad row aborts the write. You will not get a half-written runs file from a failed pass.

Replay opens the samples file and the runs file. It sorts each list again. It checks the median, p90, p99, min, and max. Then it checks that this article still holds the locked p99 text.

I keep the samples next to the article for that check. Delete them and replay fails. A new timing run writes new samples, and it will not match this text until the quotes change.

The one-worker TCP call uses the same struct and the same NODELAY flag. It sends to one socket, not eight. That is why its rate is higher and its p99 is lower.

Inside one flushed batch, the first tick and the last tick share one completion stamp. Their median gap on pass 2 was 130200 ns. The shared dump dominates that gap.

The HMAC key is the lab bytes lab-hmac-key. It lives in the protocol module. The template does not contain it. Do not reuse that key on a real route.

Canonical JSON sorts keys and drops spaces. The body is ASCII. Seq 3 is the body locked by the unit test.

```python
return json.dumps(record(seq), separators=(",", ":"), sort_keys=True).encode("ascii")
```

Spaced JSON uses default dumps, so the signature will not match. Verify uses compare_digest over SHA-256. A mismatch returns false, and the server answers 401.

```python
return hmac.new(HMAC_KEY, body, hashlib.sha256).hexdigest()
```

The HTTP request is HTTP/1.1 POST `/ticks`. The signature header is X-Lab-Sig. Eight connections stay open for the whole pass. A status other than 204 fails a healthy pass.

The bad-signature probe sends the signature of seq 0 on the body of seq 1. Each of 8 workers must answer 401. That probe returned 8 rejects.

The Lambda in the template is Python 3.12, with 256 MB and a 3 second timeout. It calls GetSecretValue on every invoke. Cold start and invoke duration are MISSING. The measured check is the local server plus the 401 probe.

Amazon API Gateway uses payload format 2.0 and AWS_IAM. Anonymous calls are closed. This lab did not deploy, so the secret was not fetched from AWS.

The EC2 role can put objects on the results prefix and write two log actions. The Lambda role can write those log actions and read its secret. Neither role can call kinesis:PutRecords.

The bucket blocks public access and uses AES256. I did not upload the runs file. The S3 gateway endpoint has no hourly fee. The PrivateLink logs endpoint lists at 0.010000 USD per hour in one zone.

Percentile is nearest rank. Rank is ceil of the percent over 100, times the count. The index is rank minus one. For 5000 samples, the p99 rank is 4950, so the value sits at index 4949.

```python
rank = math.ceil(pct / 100 * len(ordered))
index = min(len(ordered), max(1, rank)) - 1
return ordered[index]
```

I store every quoted sample list in the samples file. Replay recomputes min, median, p90, p99, and max. A fresh timing run will move. Replay of this file will not.

Warmup sends 400 ticks on each healthy shape before pass 1. Those ticks stay out of the report. Run the lab with one command from this folder.

```text
python -m wide_fanout.experiment
```

Then lock the published numbers with the grid and with replay.

```text
python -m wide_fanout.matrix
python -m wide_fanout.replay
```

The matrix command writes results/matrix.json. Missing counts in that file match this text. A second machine should get the same missing counts. The template has 29 resources and 24 resource types. The checklist covers 21 of those types.

![Local build transcript: 29 resources, pass 2 p99, 20 tests](figures/04-build.svg)

The process writes the runs file, the samples file, the CSV, and the fees file. Measured spend is 0 USD. The idle-hour list price is 0.226548 USD.

Run the unit tests with unittest discover.

```text
python -m unittest discover -s wide_fanout -p test_*.py
```

Twenty tests passed on this host. They lock the 499 loss, the tail of 200, the cap tail of 0, the 4974 shard reject, the wide tail of 51, the alarm rollback, the 401, and the closed template.

| Setting | Value |
| --- | --- |
| Ticks | 5000 |
| Workers | 8 |
| Counts swept | 1, 100, 400, 500 |
| Tail if 400 and flush is off | 200 |
| Tail if 500 and flush is off | 0 |
| Warmup ticks | 400 |
| Passes | 3 |
| Headline pass | 2 |
| Record | `<QqI`, 20 bytes |
| HMAC | SHA-256, lab key not in the template |
| HTTP | POST /ticks |
| Nagle probe | 16 ticks |
| Python | 3.14.2 |
| Platform | Windows-10-10.0.19044-SP0 |
| List-price Region | us-east-1 |
| Instance launched | none |
| EC2 permission | s3:PutObject on results, plus two log actions |
| Lambda permission | two log actions, plus GetSecretValue |
| Denied | kinesis:PutRecords and kinesis:PutRecord |
| Template | YAML, 29 resources, 24 resource types |
| Route auth | AWS_IAM |
| Alarm | missing >= 1, evaluated on this book |
| Replay | python -m wide_fanout.replay |

Use these settings when you want this locked result. Replay will match the quoted ns. A new timing run on another host will move them, and the tail of 200 will not.

## Validation method

The host system is Windows. The platform string is Windows-10-10.0.19044-SP0. Python is 3.14.2. I ran one process, and I did not pin the CPU.

Every healthy path saw the same book. The book held 5000 ticks. The fan-out used 8 workers. There was no sleep between ticks. Dupes had to stay at 0.

The count sweep used that same book and those same 8 workers. It ran after the three passes. Counts were 1, 100, 400, and 500. Each count ran once with flush on and once with flush off.

The pass rule for a healthy path is strict. Delivered ticks must equal 5000, and missing must equal 0. Dupes must equal 0. HTTP rejects must equal 0. Any miss raises.

The pass rule for count 400 with flush off is the opposite on purpose. Delivered must equal 4800, and missing must equal 200. If the tail survives, the run raises.

The pass rule for count 500, count 100, and count 1 with flush off is missing equal to 0 on the 5000-tick book. The expected tail is the book modulo the count. A nonzero remainder loses ticks when flush is off, and that includes count 500 on a book of 4999.

The percentile method is nearest rank. I report min, median, p90, p99, and max. I do not drop the max. Replay recomputes those five fields from the stored samples.

I divide delivered ticks by loop time and then multiply by 1e9. I round that rate to 1 decimal place. The headline pass is pass 2. I still publish pass 1 and pass 3.

![Validation gate: 3 passes, 4 counts, 8 rejects, and a 16-tick Nagle probe](figures/05-validation.svg)

Pass 1 TCP p99 was 240800 ns. Pass 2 was 229200 ns. Pass 3 was 210100 ns. All three sit under the HTTP p99 of that same pass.

Pass 1 HTTP p99 was 529600 ns. Pass 2 was 449800 ns. Pass 3 was 513000 ns. All three sit under the batch p99 of that same pass.

Pass 1 batch p99 was 24075600 ns. Pass 2 was 24066100 ns. Pass 3 was 28535700 ns. The rank stayed the same, and the pass 3 batch got slower.

The production reader is a pass rule too. On TCP it must keep 5000 and stay OK. On the drop it must keep 4800, skip seq 4800, and raise ALARM. The flush rollback must keep 5000 and return OK.

The bad-signature rule is 8 attempts and 8 status 401 replies. A 204 on that probe fails the run. The Nagle probe is 16 ticks, not 5000, so I do not mix its p99 into the headline.

The one-worker calls are a later measurement on the same book. They are not inside the three passes. I use them for width, and I label them as a separate call.

I run the shapes in one process. I do not start a second book in parallel. A second book would mix the clocks, and the rank would be harder to read.

The drop is allowed to miss 200. Any other missing count on that call raises. That lock stops a silent change to the batch size.

Replay is the last gate. If a quote drifts from the samples, replay exits with an error. I ran that gate on this text.

The unit tests do not lock ns. They lock delivery, the cap tail, the reader alarm, HMAC, and the template text. Replay locks the published ns.

| Check | Condition | Runs | Metric | Pass rule |
| --- | --- | ---: | --- | --- |
| Healthy delivery | 5000 ticks, 8 workers | 3 | missing | 0 |
| Book 4999, count 500, flush off | 8 workers | 1 | missing | 499 |
| Book 4800, count 400, flush off | 8 workers | 1 | missing | 0 |
| Book 4999, count 500, flush on | retest | 1 | missing | 0 |
| Count 400, flush off | book 5000, batch 400 | 1 | missing | 200 |
| Count 500, flush off | book 5000, the record cap | 1 | missing | 0 |
| Count 100 and count 1 | flush off | 1 each | missing | 0 |
| Rank | same host, no sleep | 3 | p99 order | TCP, then HTTP, then batch |
| Reader | drop, then flush | 1 pair | decisions and alarm | 4800 ALARM, then 5000 OK |
| Bad signature | 8 workers, one bad body each | 1 | status | 401 |
| Replay | stored samples | 1 | p99 fields | match the runs file |
| Spend | this process | 1 | USD | 0 |

The healthy row is the fair residence comparison, with 3 runs and 0 missing ticks. The book grid uses the same 8 workers and ran after those passes. Replay checks the quoted ns and the locked missing counts, including 499 of 4999 and 0 of 4800.

## Measured results

Pass 2 is the headline row. TCP median was 153400 ns, and TCP p90 was 188100 ns. TCP p99 was 229200 ns. TCP min was 119600 ns, and TCP max was 480500 ns.

TCP missing was 0, and TCP dupes were 0. The TCP rate was 6209.6 ticks per second. That rate comes from 5000 ticks over a loop time of 805211300 ns.

HTTP median was 390500 ns, and HTTP p90 was 415800 ns. HTTP p99 was 449800 ns, and HTTP max was 952500 ns. HTTP missing was 0, and HTTP rejects were 0. The rate was 2540.2 ticks per second.

The HTTP change against TCP p99 was 96.2 percent. Flush-batch median was 23329100 ns, and p90 was 23899100 ns. Batch p99 was 24066100 ns, and batch max was 24080600 ns.

Flush missing was 0, and flush dupes were 0. The batch rate was 186939.6 ticks per second. The change against TCP p99 was 10400.0 percent.

![Flush-on p99 by count, with pass 2 TCP as the short bar](figures/06-counts.svg)

Cost for every local path was 0 USD. I price one idle hour at 0.226548 USD. Idle hour plus one book is 0.251618 USD. Those two figures are list prices. The measured bill is still 0 USD.

Errors on the three healthy paths were 0. I count dupes, rejects, and missing ticks as errors. The drop path is outside this healthy table, because its missing count is the failure.

| Path | Median nanoseconds | p90 nanoseconds | p99 nanoseconds | Ticks per s | Errors | Cost USD | p99 change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| TCP | **153400** | 188100 | **229200** | 6209.6 | 0 | 0 | 0 percent |
| HTTP HMAC | 390500 | 415800 | 449800 | 2540.2 | 0 | 0 | 96.2 percent |
| Batch flush | 23329100 | 23899100 | 24066100 | 186939.6 | 0 | 0 | 10400.0 percent |

TCP wins residence on pass 2, at a p99 of 229200 ns. HTTP is 96.2 percent higher and lost 0 ticks. The batch p99 is 10400.0 percent higher, and its drain rate is the larger of the three.

Read the drain with the median, or the batch will look faster than it feels. Batch drain was 186939.6 ticks per second against a TCP drain of 6209.6. The batch median wait was 23329100 ns against a TCP median of 153400 ns.

That drain is also past the shard caps. 186939.6 records per second is 186.9 times 1000. The 30-byte blob produces 5608188.0 bytes per second, which is 5.6 times 1 MB per second. I did not call the shard, so this is a limit check, not a throttle trace.

The three passes did not swap the winner. TCP p99 values were 240800, then 229200, then 210100 ns. HTTP p99 values were 529600, then 449800, then 513000 ns. Batch p99 values were 24075600, then 24066100, then 28535700 ns.

I will not average those three passes into a new headline. Pass 2 stays the quoted row. Pass 3 shows the batch can move up and still lose the rank.

Count 1 is the slow lossless path. Flush-on p99 was 135070400 ns, which is 441.3 percent above the count-100 flush-on p99 of 24951700 ns. The flush-off count-1 call landed at 145927700 ns, so I do not treat one count-1 p99 as stable.

Count 100, count 400, and count 500 with flush on landed at 24951700, 24213800, and 24427300 ns. They cluster. The loss difference is the remainder, not this p99 band.

![One worker versus eight workers on TCP and on the flush batch](figures/07-workers.svg)

One TCP worker had p99 54500 ns and a rate of 54771.0 ticks per second. Eight workers on pass 2 had p99 229200 ns. That is 320.6 percent higher. Width is a real share of TCP residence.

One batch worker had p99 4389200 nanoseconds. Eight workers on pass 2 had p99 24066100 nanoseconds. That is 448.3 percent higher. The extra parses cost residence, and they do not cause the 200 missing ticks.

The production reader kept 5000 TCP decisions and stayed OK. It kept 4800 on the drop, skipped 200, and raised ALARM. The rollback kept 5000 and returned OK. The 500 cap with flush off also kept 5000 and stayed OK.

Inside the pass 2 flush batch, first-tick median minus last-tick median was 130200 nanoseconds. The tail of 200 had p99 22567700 nanoseconds. Position does not explain the lost ticks. The missing seq values have no sample at all.

TCP loop time on pass 2 was 805211300 nanoseconds. HTTP loop time was 1968326000 nanoseconds. The batch loop time was 26746600 nanoseconds. The batch finishes the book first, and one tick still waits.

The code always quotes pass 2. It does not hunt for the fastest pass. Pass 3 can be faster for TCP and still not become the headline.

The paced shard run is a different clock. Its p99 is 4949483300 ns, not the flush p99 of 24066100 ns. I keep both, because one is the local dump and the other is the cap.

## Failures and fixes

The failed path is count 400 with flush left off. Each worker got 4800 ticks. Last seq was 4799, and missing was 200. The reader kept 4800, skipped seq 4800 first, and raised ALARM.

![Count 400 flush off, count 400 flush on, and count 500 flush off](figures/08-failure.svg)

The cause is the flush guard around deliver. Deliver runs when pending hits the count. After seq 4999, 200 records remain. Flush false skips deliver and then sends None.

The workers exit when they read None. They never parse the tail, so the loss is quiet. Dupes stayed at 0. The bug is absence rather than a double tick.

The fix is one extra call after the loop. If flush is true, call deliver, and then send None. The pass 2 flush retest delivered 5000, missing was 0, and last seq was 4999. The reader then returned OK.

Count 500 with flush off did not need that extra call on the 5000-tick book. It delivered 5000, and the reader stayed OK. On a book of 4999 that same count lost 499 of 4999. The flush retest kept 4999, and last seq was 4998.

A second fault is spaced JSON. The signer used the compact body. Default dumps add spaces. Verify returned false. Both sides now use the canonical body, and the healthy HTTP passes had 0 rejects.

The bad-signature probe is the security failure I want. Eight workers sent a mismatched signature. All 8 got status 401. A good tick on the healthy path still got 204.

The Nagle probe did not show the hold I expected. On 16 ticks, NODELAY p99 was 279800 nanoseconds and Nagle-on p99 was 281500 nanoseconds. That is 0.6 percent. The medians were 161000 and 151100 nanoseconds. I do not add a Nagle penalty from this probe.

The sweep saw the same 200 missing ticks on a later count-400 call. Its p99 was not the same value as the stored drop. I quote the stored drop for the reader, and I quote the sweep in the count table.

| Case | Expected | Actual | Cause | After the fix |
| --- | --- | --- | --- | --- |
| Count 400, flush off | 5000 keeps | 4800 keeps, ALARM, last seq 4799 | No final deliver | Flush kept 5000, alarm OK |
| Count 500, book 5000, flush off | A loss at the cap | 5000 keeps, alarm OK | 5000 divides 500 | No flush required on this book |
| Count 500, book 4999, flush off | 4999 keeps | 4500 keeps, ALARM, last seq 4499 | 4999 does not divide 500 | Flush kept 4999, alarm OK |
| Spaced HMAC | Reject | verify returns false | Spaces in JSON | Canonical body verifies |
| Bad signature | 401 | 8 of 8 got 401 | Signature of the wrong body | Healthy passes still got 204 |
| Nagle on, 16 ticks | A long hold | p99 281500 nanoseconds, median 151100 nanoseconds | Loopback did not hold | Headline path stays NODELAY |
| Nagle on, 5000 ticks | A long hold | p99 242600 ns, 5.8 percent above TCP, 0 missing | Loopback still did not hold | Headline path stays NODELAY |
| One-shard burst | 5000 accepted | 26 accepted, 4974 rejected | Record rate, not bytes | Pace, or pay for 187 shards |
| Wide 30000-byte record | Count 500 fits | 15002000 bytes, over 10 MiB | Byte cap fits 349 | Flush off then drops 51 of 400 |
| Pass 3 batch | A stable p99 | 28535700 nanoseconds | This host moved | Rank still TCP, HTTP, batch |

The cap case is the failure that matters, by 499 of 4999 on all 8 workers. The 200 of 5000 at count 400 is the same remainder rule. Nagle on for 5000 ticks did not add the hold I expected, at p99 242600 ns.

## Limits

I made 0 AWS API calls. Region round trip time is MISSING. Do not add these local nanoseconds to a guessed NLB hop. The sum would be a fiction.

I did not create the NLB, so its time is MISSING. The TCP number is sockets on 127.0.0.1. It is not a load balancer delay, and it is not a cross-AZ delay.

I did not call PutRecords, so service time is MISSING. The batch number is local dumps, local queues, and parses. The shard ratios use the published caps and the measured drain. They are not a throttled call.

I did not invoke Lambda, so invoke duration is MISSING. API Gateway time is MISSING for the same reason. The secret-read fee is the list price of 5000 GetSecretValue calls, not a bill.

Nagle on for all 5000 ticks had p99 242600 ns. That is 5.8 percent above the pass 2 TCP p99, with 0 ticks lost. The one-worker runs are still a later call, not a pass inside the headline loop.

The template root disk is 8 GB gp3. Its list price is 0.000877 USD per hour. A fresh timing run will move the nanoseconds. Replay will not.

No socket talked to a venue, so market impact is MISSING. Measured spend is 0 USD. The 0.226548 USD hour is a us-east-1 list price for resources I did not launch.

| Untested item | Boundary | If you ignore it | What to do |
| --- | --- | --- | --- |
| AWS API latency | 0 calls | You will quote a false Region p99 | Keep the local number labeled local |
| NLB hop | Template only | You will hide balancer time | Time the NLB before you add it |
| PutRecords round trip | 0 calls | You will treat the pace clock as service time | Keep 4949483300 ns labeled local |
| Lambda duration | Stub not called | You will treat 449800 nanoseconds as Lambda | Leave invoke duration MISSING |
| 187 shards | Only if you keep the fast drain | You will hide a 2.805000 USD hour | Pace on one shard, or pay for 187 |
| Venue | No order socket | You might invent a fill | Send no orders |
| Fresh timing | Samples file is the lock | You will mismatch the article | Run replay, not a new clock |

Local TCP is the right pick inside this locked run, at p99 229200 nanoseconds. It is the wrong quote for a Region, for an NLB, or for a Lambda invoke. Those three times stay MISSING until a deployed test records them.

## Clean up

This process created no stack. Measured spend is 0 USD. The fees file records that 0 USD and the us-east-1 list prices below.

I did not run a stack delete, because there is no stack id. A reader who deploys must delete the stack they named. The idle hour at these list rates is 0.226548 USD.

```text
aws cloudformation delete-stack --stack-name wide-fanout-lab
```

Replace wide-fanout-lab with the real stack name before you run that command. The EC2 role allows s3:PutObject on the results prefix and two log actions. The Lambda role adds secretsmanager:GetSecretValue only.

Neither role allows kinesis:PutRecords. The risk is a shard hour with no writer, and a secret read on every future tick. Roll back a count gap with flush, then delete the stack you created.

| Resource | Delete step | How I checked | Fee if left for 1 hour |
| --- | --- | --- | --- |
| CloudFormation stack | delete-stack with the real name | 0 API calls, no stack id | 0.226548 USD, gp3 line excluded |
| Amazon EC2 c7i.xlarge | Goes with the stack | No instance id | **0.178500 USD** |
| Root gp3, 8 GB | Goes with the instance | Size is in the template | 0.000877 USD |
| 187 shards for the fast drain | Do not launch them to copy the local rate | Drain was 186939.6 per second | 2.805000 USD |
| Elastic Load Balancing | Goes with the stack | NLB was not created | 0.022500 USD, LCU 0 |
| Amazon Kinesis Data Streams | Goes with the stack | PutRecords not granted | 0.015000 USD per shard |
| AWS PrivateLink | Goes with the stack | No packet sent | 0.010000 USD for one zone |
| AWS Secrets Manager | Goes with the stack | Secret was not fetched | 0.000548 USD of the monthly 0.40 |
| One book, if invoked | Do not leave the route up | 0 invokes here | 0.025000 secret plus 0.000070 PUT |
| Amazon S3 gateway | Goes with the stack | PUT not run | 0 USD |
| Local samples | Keep the samples file | Replay must find it | 0 USD |

A reader stack still needs delete-stack, or the instance, the NLB, and the shard can bill the hour above. I checked this process with 0 API calls and no stack id. The samples file stays, because replay is the lock.

## Takeaway

Use TCP when one tick must reach 8 local workers quickly. Pass 2 p99 was 229200 nanoseconds, the reader kept 5000, and the alarm stayed OK. Replay will reproduce that p99 from the samples file.

Flush every count that leaves a remainder. Without that call, count 400 drops 200 of 5000 and the reader raises ALARM. With that call, the reader returns OK.

Use count 500 or count 100 only when that count divides the book and you might forget the flush. On 5000 ticks both lost 0 with flush off. On 4999 ticks, count 500 lost 499 of 4999.

Do not quote 186939.6 ticks per second as a shard. It is 186.9 times the record cap. Do not quote 449800 nanoseconds as Lambda. Spend here was 0 USD.

| Choice | Use when | Skip when | Gain | Cost | Main risk |
| --- | --- | --- | --- | --- | --- |
| **TCP fan-out** | You need short residence on one host | You need a Region or NLB number | p99 229200 nanoseconds, 5000 keeps, alarm OK | 0 USD here | Quoting local nanoseconds as AWS |
| Count 500 or 100 | The count divides the book | The book leaves a remainder | 0 lost ticks when it divides | 0 USD here | **499 of 4999 if you skip flush** |
| Count 400 | You already flush at exit | Flush might be skipped | Fast drain if you flush | 0 USD here | **200 ticks and ALARM** |
| HTTP HMAC | You need a signed check | You need the fastest p99 | 0 rejects, and 8 bad calls got 401 | 0 USD here | Secret fetch was not called |

Pick TCP for this lab, because p99 is 229200 nanoseconds and the reader kept 5000. Flush a count that does not divide the book. Replay the samples before you quote any other nanosecond from a new clock.
