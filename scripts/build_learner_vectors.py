#!/usr/bin/env python3
"""Create a private embedding COPY file from reviewed, content-hashed inputs.

Dry run by default. Paid calls use the deployed model and shared budget hooks,
with an additional ceiling for the entire ledger while this job is running.
Re-running reuses only previously saved vectors for byte-identical inputs.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import struct
import sys

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lexicon_search.api_budget import OnlineModelBudget, money_units
from lexicon_search.config import load_config
from lexicon_search.embeddings import BailianEmbeddingClient

MODEL = 'text-embedding-v4'
DIM = 1024
VECTOR = struct.Struct('<1024f')


def read_inputs(path):
    result = {}
    with gzip.open(path, 'rt', encoding='utf8') as source:
        for line in source:
            key, value = json.loads(line)
            if (not value.strip() or len(value.encode()) > 8192 or key in result
                    or hashlib.sha256(value.encode()).hexdigest() != key):
                raise ValueError('Bad input digest, duplicate or invalid length')
            result[key] = value
    if not result:
        raise ValueError('Empty input')
    return result


def unpack(blob):
    values = VECTOR.unpack(blob)
    if not all(map(math.isfinite, values)) or not any(values):
        raise ValueError('Bad cached vector')
    return values


def open_checkpoint(path):
    c = sqlite3.connect(path)
    c.execute('pragma synchronous=FULL')
    c.execute('''create table if not exists cache(
        model text not null, digest text not null, data blob not null,
        primary key(model,digest))''')
    return c


def pending_keys(inputs, c):
    done = set()
    for key, vector in c.execute('select digest,data from cache where model=?', (MODEL,)):
        if key in inputs:
            unpack(vector)
            done.add(key)
    return [k for k in inputs if k not in done]


async def build(inputs, todo, db, client, *, delay, batch_size):
    for start in range(0, len(todo), batch_size):
        batch = todo[start:start+batch_size]
        vectors = await client.embed_texts([inputs[k] for k in batch])
        with db:
            for key, vec in zip(batch, vectors, strict=True):
                blob = VECTOR.pack(*vec)
                unpack(blob)
                db.execute('insert into cache values(?,?,?)', (MODEL, key, blob))
        if start % (batch_size*50) == 0 or start + len(batch) == len(todo):
            print('New vectors', start+len(batch), '/', len(todo), flush=True)
        if start+len(batch) < len(todo):
            await asyncio.sleep(delay)


def export_copy(inputs, db, target):
    tmp = target.with_suffix('.part')
    with gzip.open(tmp, 'wt', compresslevel=1, encoding='utf8') as f:
        rows = csv.writer(f, lineterminator='\n')
        for key in inputs:
            result = db.execute('select data from cache where model=? and digest=?',
                                (MODEL, key)).fetchone()
            if result is None:
                raise ValueError('Vector missing')
            rows.writerow([MODEL, key, '[' + ','.join(format(n, '.9g') for n in unpack(result[0])) + ']'])
    os.replace(tmp, target)


def shared_budget(config, ceiling):
    ledger = Path(config.api_budget_ledger)
    if not (config.semantic_enabled and config.embedding_model == MODEL and
            config.embedding_dim == DIM and not config.use_demo_embeddings
            and ledger.is_absolute() and ledger.is_file() and ledger.stat().st_size):
        raise ValueError('Requires deployed real model and existing shared ledger')
    with sqlite3.connect(ledger.as_uri()+'?mode=ro', uri=True) as c:
        if c.execute('select version from budget_metadata').fetchone() is None:
            raise ValueError('Unknown ledger')
    upper = money_units(ceiling)
    if not 0 < upper <= min(money_units(config.api_budget_total_cny), money_units('1')):
        raise ValueError('Invalid or excessive ledger ceiling')
    return OnlineModelBudget(str(ledger), total_cny=ceiling, daily_cny=config.api_budget_daily_cny)


async def execute(opts, inputs, pending, db):
    config = load_config()
    budget = shared_budget(config, opts.ledger_ceiling)
    batches = pending if opts.limit is None else pending[:opts.limit]
    totals = {'calls': 0, 'tokens': 0}

    async def account(response):
        await budget.response(response)
        if response.is_success:
            attempt = response.request.extensions['online_budget_id']
            with budget._connection() as c:
                status, tokens = c.execute('select status,prompt_tokens from model_attempts where id=?',
                                           (attempt,)).fetchone()
            if status != 'usage_confirmed':
                raise ValueError('Provider token usage unavailable. Check ledger before resuming.')
            totals['calls'] += 1
            totals['tokens'] += tokens
            if totals['calls'] % 50 == 0:
                print('Usage', totals, flush=True)

    try:
        hooks = {'request': [budget.request], 'response': [account]}
        async with httpx.AsyncClient(base_url=config.bailian_base_url, timeout=45,
                                     event_hooks=hooks, trust_env=False) as http:
            client = BailianEmbeddingClient(api_key=config.bailian_api_key,
                base_url=config.bailian_base_url, model=MODEL, dimension=DIM,
                http_client=http, max_retries=0)
            await build(inputs, batches, db, client, delay=opts.delay, batch_size=opts.batch_size)
    finally:
        print('Confirmed usage', totals, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--ledger-ceiling', default='0.79')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--delay', default=.12, type=float)
    parser.add_argument('--batch-size', type=int, choices=range(1, 11), default=10)
    opts = parser.parse_args()
    if not .05 <= opts.delay <= 60 or (opts.limit is not None and opts.limit <= 0):
        parser.error('Invalid delay or limit')
    os.umask(0o077)
    inputs = read_inputs(opts.inputs)
    db = open_checkpoint(opts.checkpoint)
    try:
        pending = pending_keys(inputs, db)
        print('Required', len(inputs), 'of which missing', len(pending), flush=True)
        if pending and opts.execute:
            asyncio.run(execute(opts, inputs, pending, db))
            pending = pending_keys(inputs, db)
        if not pending:
            export_copy(inputs, db, opts.target)
            print('Complete', len(inputs), flush=True)
        else:
            print('No COPY export. Missing', len(pending), flush=True)
    finally:
        db.close()


if __name__ == '__main__':
    try:
        main()
    except httpx.HTTPStatusError as exc:
        raise SystemExit(f'Model HTTP {exc.response.status_code}. Check usage before resuming.') from None
    except httpx.TransportError:
        raise SystemExit('Model transport error. Reservation retained. Check usage before resuming.') from None
