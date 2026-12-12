"""CLI: python -m meldesystem.mailimport export|analyze|apply ..."""
from __future__ import annotations

import argparse

from . import analyze, apply, export


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='python -m meldesystem.mailimport',
        description='Altbestand aus dem Hausmeisterei-Postfach exportieren, gruppieren und importieren.',
    )
    sub = parser.add_subparsers(dest='command', required=True)

    p_export = sub.add_parser('export', help='IMAP-Postfach nur lesend als .eml exportieren')
    export.add_arguments(p_export)

    p_analyze = sub.add_parser('analyze', help='Mails gruppieren und den Prüfplan schreiben')
    analyze.add_arguments(p_analyze)

    p_apply = sub.add_parser('apply', help='Geprüften Plan in die Datenbank übernehmen')
    apply.add_arguments(p_apply)

    args = parser.parse_args(argv)
    if args.command == 'export':
        return export.run(args)
    if args.command == 'analyze':
        return analyze.run(args)
    if args.command == 'apply':
        return apply.run(args)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
