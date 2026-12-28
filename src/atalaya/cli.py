"""Línea de órdenes `atalaya` (contracts/cli.md)."""

from __future__ import annotations

import argparse
import random
import re
import sys
import unicodedata
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from sqlalchemy import select

from atalaya.config import Settings
from atalaya.launcher import LauncherError, resolve_bind, serve

DEFAULT_PAIRS_PER_TOPIC = 30
DEFAULT_NEIGHBORS_PER_TOPIC = 20
DEFAULT_SEED = 2026


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atalaya")
    commands = parser.add_subparsers(dest="command", required=True)

    serve_cmd = commands.add_parser("serve", help="arranca la aplicación web")
    serve_cmd.add_argument("--host", default=None)
    serve_cmd.add_argument("--port", type=int, default=None)

    calibrate = commands.add_parser("calibrate", help="calibración de umbrales de similitud")
    steps = calibrate.add_subparsers(dest="step", required=True)
    sample = steps.add_parser("sample", help="prepara los pares que etiqueta el analista")
    sample.add_argument(
        "--per-topic", type=int, default=DEFAULT_PAIRS_PER_TOPIC, help="pares por tramos"
    )
    sample.add_argument(
        "--neighbors",
        type=int,
        default=DEFAULT_NEIGHBORS_PER_TOPIC,
        help="pares de vecinos más próximos por tema",
    )
    sample.add_argument("--topic", type=int, default=None, help="id de un solo tema")
    sample.add_argument("--out", type=Path, default=None)
    sample.add_argument("--seed", type=int, default=DEFAULT_SEED)
    fit_cmd = steps.add_parser("fit", help="calcula los umbrales a partir de los pares etiquetados")
    fit_cmd.add_argument("paths", type=Path, nargs="+")
    fit_cmd.add_argument(
        "--dry-run", action="store_true", help="muestra el informe sin escribir ningún archivo"
    )
    return parser


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def _calibrate_sample(settings: Settings, args: argparse.Namespace) -> int:
    from atalaya.db.models import Topic
    from atalaya.db.session import build_engine, build_session_factory
    from atalaya.signals.calibration import (
        CalibrationError,
        free_path,
        labelled_pairs,
        neighbor_pairs,
        sample_pairs,
        write_pairs_csv,
    )
    from atalaya.signals.embeddings import embed_missing_documents

    with build_session_factory(build_engine(settings))() as session:
        embedded = embed_missing_documents(session)
        session.commit()
        if embedded:
            print(f"Embeddings calculados para {embedded} documentos que no lo tenían.")
        query = select(Topic).order_by(Topic.id)
        if args.topic is not None:
            query = query.where(Topic.id == args.topic)
        topics = list(session.scalars(query))
        if not topics:
            print("atalaya calibrate sample: no hay ningún tema con ese id.", file=sys.stderr)
            return 2
        # Los pares de CSV anteriores no se repiten (ya están etiquetados o pendientes).
        seen = labelled_pairs(settings.calibration_dir)
        pairs = []
        try:
            for topic in topics:
                strata = sample_pairs(session, topic, per_topic=args.per_topic, seed=args.seed)
                strata = [p for p in strata if frozenset((p.doc_a.id, p.doc_b.id)) not in seen]
                seen |= {frozenset((p.doc_a.id, p.doc_b.id)) for p in strata}
                near = neighbor_pairs(
                    session, topic, count=args.neighbors, exclude=seen, seed=args.seed
                )
                seen |= {frozenset((p.doc_a.id, p.doc_b.id)) for p in near}
                mixed = strata + near
                # Mezcla: que la posición no delate si un par viene de tramos o de vecinos.
                random.Random(args.seed).shuffle(mixed)  # noqa: S311 (no criptografía)
                pairs += mixed
                print(f"{topic.name}: {len(strata)} por tramos, {len(near)} vecinos.")
        except CalibrationError as exc:
            print(f"atalaya calibrate sample: {exc}", file=sys.stderr)
            return 2
        today = date.today().isoformat()
        name = f"pares-{_slug(topics[0].name)}-{today}.csv" if args.topic else f"pares-{today}.csv"
        out = free_path(args.out or settings.calibration_dir / name)
        write_pairs_csv(pairs, out)
        print(f"{len(pairs)} pares escritos en {out}")
    return 0


def _calibrate_fit(settings: Settings, args: argparse.Namespace) -> int:
    from atalaya.signals.calibration import (
        CalibrationError,
        fit,
        read_labels,
        render_report,
        write_thresholds,
    )

    try:
        result = fit(read_labels(args.paths))
    except CalibrationError as exc:
        print(f"atalaya calibrate fit: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        print(render_report(result, args.paths, date.today()))
        print("(--dry-run: no se ha escrito ningún archivo)")
        return 0
    try:
        thresholds, report, copies = write_thresholds(
            result,
            args.paths,
            config_dir=settings.config_dir,
            calibration_dir=settings.calibration_dir,
            today=date.today(),
        )
    except CalibrationError as exc:
        print(render_report(result, args.paths, date.today()))
        print(f"atalaya calibrate fit: {exc}", file=sys.stderr)
        return 2
    print(thresholds.read_text(encoding="utf-8"))
    print(f"Informe: {report}")
    for copy in copies:
        print(f"Copia sin texto: {copy}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    settings = Settings()  # DATABASE_URL llega del entorno
    if args.command == "serve":
        try:
            host, port = resolve_bind(
                host=args.host,
                port=args.port,
                in_container=settings.atalaya_in_container,
                default_port=settings.atalaya_port,
            )
        except LauncherError as exc:
            print(f"atalaya serve: {exc}", file=sys.stderr)
            return 2
        serve(host, port)
        return 0
    if args.step == "sample":
        return _calibrate_sample(settings, args)
    return _calibrate_fit(settings, args)


if __name__ == "__main__":
    raise SystemExit(main())
