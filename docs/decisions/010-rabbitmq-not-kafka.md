# 010. RabbitMQ instead of Kafka

- Status: Accepted; not in use: the AI scan reads over HTTP ([042](042-anomaly-service.md))
- Date: 2026-10-20

## Context

Upcoming services need asynchronous work: deferrable jobs (attendance anomaly scans,
timetable generation, reports), notifications, and sensor events.

## Decision

Use **RabbitMQ** as the message broker when the first async service is added. No
Kafka.

## Why

- Our need is **job queues** (one worker takes one job, ack/retry, dead-letter),
  which is RabbitMQ's core model. Kafka is built for high-throughput event logs and
  replay, which we do not need.
- RabbitMQ is light enough for a laptop cluster; Kafka needs several brokers plus
  KRaft and much more RAM.
- KEDA has a native RabbitMQ scaler (queue length) for later carbon-aware worker
  scaling.
- Fewer moving parts = easier to demo and explain.

## Trade-offs

- No long-term event replay. If the sensor stream ever needs replay or analytics over
  history, revisit (Kafka or a time-series database) with a new decision.
