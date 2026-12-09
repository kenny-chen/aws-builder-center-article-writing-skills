"""Behavior tests for the fan-out stand-ins and the template."""

from __future__ import annotations

import unittest
from pathlib import Path

from wide_fanout.matrix import expect_missing
from wide_fanout.measure import run_batch, run_http, run_http_rejects, run_tcp
from wide_fanout.bounds import burst_accept, request_groups
from wide_fanout.pricing import price_window, root_hour, shards_for_rate
from wide_fanout.production import read_path
from wide_fanout.protocol import (
    TAIL,
    TICKS,
    alarm_for_missing,
    canonical,
    cap_report,
    percentile,
    sign,
    spaced,
    tail_count,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template.yaml"

TYPES = [
    "AWS::EC2::VPC",
    "AWS::EC2::Instance",
    "AWS::ElasticLoadBalancingV2::LoadBalancer",
    "AWS::Kinesis::Stream",
    "AWS::Lambda::Function",
    "AWS::ApiGatewayV2::Api",
    "AWS::IAM::Role",
    "AWS::S3::Bucket",
    "AWS::Logs::LogGroup",
    "AWS::SecretsManager::Secret",
    "AWS::CloudWatch::Alarm",
    "AWS::EC2::VPCEndpoint",
]


class PercentileTests(unittest.TestCase):
    def test_nearest_rank(self) -> None:
        samples = [10, 20, 30, 40]
        self.assertEqual(percentile(samples, 50), 20)
        self.assertEqual(percentile(samples, 90), 40)
        self.assertEqual(percentile(samples, 99), 40)

    def test_tail_size(self) -> None:
        self.assertEqual(TICKS, 5000)
        self.assertEqual(TAIL, 200)
        self.assertEqual(tail_count(5000, 400), 200)
        self.assertEqual(tail_count(5000, 500), 0)
        self.assertEqual(tail_count(5000, 100), 0)
        self.assertEqual(tail_count(5000, 1), 0)

    def test_small_json_binds_on_record_count(self) -> None:
        report = cap_report(len(canonical(4999)))
        self.assertEqual(report["binds_first"], "record-count")
        self.assertTrue(report["under_api_10mib"])
        self.assertTrue(report["under_guide_5mib"])
        self.assertEqual(report["payload_units_per_record"], 1)

    def test_wide_record_binds_on_request_bytes(self) -> None:
        report = cap_report(30_000)
        self.assertEqual(report["binds_first"], "request-bytes")
        self.assertFalse(report["under_api_10mib"])

    def test_cap_count_drops_nothing_when_flush_is_off(self) -> None:
        result = run_batch(10, 2, 5, False)
        self.assertEqual(result.missing_per_worker, 0)
        self.assertEqual(result.delivered_per_worker, 10)

    def test_cap_loses_the_remainder_when_the_book_does_not_divide(self) -> None:
        result = run_batch(4999, 2, 500, False)
        self.assertEqual(expect_missing(4999, 500, False), 499)
        self.assertEqual(result.missing_per_worker, 499)
        self.assertEqual(result.delivered_per_worker, 4500)
        self.assertEqual(result.last_seq, 4499)
        self.assertEqual(result.dupes, 0)


class BatchTests(unittest.TestCase):
    def test_drop_keeps_only_full_batches(self) -> None:
        result = run_batch(10, 2, 4, False)
        self.assertEqual(result.delivered_per_worker, 8)
        self.assertEqual(result.missing_per_worker, 2)
        self.assertEqual(result.last_seq, 7)
        self.assertEqual(result.dupes, 0)

    def test_flush_keeps_the_tail(self) -> None:
        result = run_batch(10, 2, 4, True)
        self.assertEqual(result.delivered_per_worker, 10)
        self.assertEqual(result.missing_per_worker, 0)
        self.assertEqual(result.last_seq, 9)
        self.assertEqual(result.dupes, 0)

    def test_alarm_fires_on_drop_and_clears_on_flush(self) -> None:
        dropped = run_batch(10, 2, 4, False)
        flushed = run_batch(10, 2, 4, True)
        self.assertEqual(alarm_for_missing(dropped.missing_per_worker), "ALARM")
        self.assertEqual(alarm_for_missing(flushed.missing_per_worker), "OK")
        self.assertEqual(alarm_for_missing(TAIL), "ALARM")
        self.assertEqual(alarm_for_missing(0), "OK")


class HmacTests(unittest.TestCase):
    def test_canonical_verifies(self) -> None:
        body = canonical(3)
        self.assertTrue(verify(body, sign(body)))
        self.assertEqual(body, b'{"px":3,"qty":1,"seq":3}')

    def test_spaced_json_does_not_verify(self) -> None:
        self.assertFalse(verify(spaced(3), sign(canonical(3))))

    def test_bad_signature_is_rejected(self) -> None:
        report = run_http_rejects(2)
        self.assertEqual(report["rejects"], 2)
        self.assertEqual(report["status"], 401)


class PathTests(unittest.TestCase):
    def test_tcp_delivers_every_tick(self) -> None:
        result = run_tcp(30, 2)
        self.assertEqual(result.delivered_per_worker, 30)
        self.assertEqual(result.missing_per_worker, 0)
        self.assertEqual(result.last_seq, 29)
        self.assertEqual(result.dupes, 0)

    def test_http_delivers_every_tick(self) -> None:
        result = run_http(10, 2)
        self.assertEqual(result.delivered_per_worker, 10)
        self.assertEqual(result.missing_per_worker, 0)
        self.assertEqual(result.rejects, 0)
        self.assertEqual(result.last_seq, 9)


class TemplateTests(unittest.TestCase):
    def test_wide_services_and_closed_network(self) -> None:
        text = TEMPLATE.read_text(encoding="utf-8")
        for name in TYPES:
            self.assertIn(f"Type: {name}", text)
        self.assertNotIn("0.0.0.0/0", text)
        self.assertNotIn("lab-hmac-key", text)
        self.assertNotIn("AuthorizationType: NONE", text)
        self.assertIn("AuthorizationType: AWS_IAM", text)
        self.assertIn("compare_digest", text)
        self.assertIn("GreaterThanOrEqualToThreshold", text)
        self.assertIn("secretsmanager:GetSecretValue", text)
        self.assertIn("VolumeType: gp3", text)
        self.assertIn("VolumeSize: 8", text)
        self.assertNotIn("kinesis:PutRecords", text)
        self.assertNotIn("kinesis:PutRecord", text)


class ProductionTests(unittest.TestCase):
    def test_drop_alarms_and_flush_clears(self) -> None:
        dropped = run_batch(10, 2, 4, False)
        flushed = run_batch(10, 2, 4, True)
        drop = read_path("drop", dropped.ticks, dropped.last_seq, dropped.missing_per_worker, dropped.delivered_per_worker)
        fix = read_path("flush", flushed.ticks, flushed.last_seq, flushed.missing_per_worker, flushed.delivered_per_worker)
        self.assertEqual(drop["decisions"], 8)
        self.assertEqual(drop["skipped"], 2)
        self.assertEqual(drop["alarm"], "ALARM")
        self.assertEqual(drop["rollback"], "flush")
        self.assertEqual(fix["decisions"], 10)
        self.assertEqual(fix["alarm"], "OK")
        self.assertEqual(fix["rollback"], "none")


class BoundTests(unittest.TestCase):
    def test_burst_record_rate_binds_before_bytes(self) -> None:
        report = burst_accept(26_746_600, 5000, 30)
        self.assertEqual(report["accepted"], 26)
        self.assertEqual(report["rejected"], 4974)
        self.assertEqual(report["binds"], "record-rate")

    def test_wide_record_leaves_a_51_tick_tail(self) -> None:
        report = request_groups(400, 30_000)
        self.assertEqual(report["per_request"], 349)
        self.assertEqual(report["missing_if_flush_off"], 51)
        self.assertTrue(report["over_api_at_500"])

    def test_small_tick_request_stays_under_both_byte_caps(self) -> None:
        report = request_groups(5000, 30)
        self.assertEqual(report["per_request"], 500)
        self.assertEqual(report["missing_if_flush_off"], 0)
        self.assertFalse(report["over_api_at_500"])


class PriceTests(unittest.TestCase):
    def test_secret_reads_cost_more_than_put_units(self) -> None:
        fees = price_window(5000)
        self.assertEqual(fees["aws_api_calls"], 0)
        self.assertEqual(fees["measured_usd"], "0.000000")
        self.assertGreater(fees["secret_reads_usd"], fees["put_units_usd"])
        self.assertEqual(fees["secret_reads"], 5000)
        self.assertEqual(fees["put_units"], 5000)
        root = root_hour()
        self.assertEqual(root["gb"], 8)
        self.assertEqual(root["hour_usd"], "0.000877")
        self.assertEqual(shards_for_rate(186939.6)["shards"], 187)
        self.assertEqual(shards_for_rate(186939.6)["hour_usd"], "2.805000")


if __name__ == "__main__":
    unittest.main()
