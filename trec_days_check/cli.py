"""Command-line interface."""
import argparse
import json
import sys
from pathlib import Path
from .checker import InputError, evaluate, fmt, load, parse_date


def main(argv=None, stdin=None, stdout=None, stderr=None):
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    parser = argparse.ArgumentParser(prog='trec-days-check', add_help=False, allow_abbrev=False)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('files', nargs='+')
    try:
        # argparse reports to the supplied stream without producing stdout.
        old_stderr = sys.stderr
        sys.stderr = stderr
        try:
            args = parser.parse_args(argv)
        finally:
            sys.stderr = old_stderr
        if args.files.count('-') > 1:
            raise InputError('stdin may only be used once')
        inputs = []
        for filename in args.files:
            if filename == '-':
                if hasattr(stdin, 'buffer'):
                    content = stdin.buffer.read().decode('utf-8', errors='strict')
                else:
                    content = stdin.read()
                    # In-memory text streams must also contain valid UTF-8 text.
                    content.encode('utf-8', errors='strict')
            else:
                content = Path(filename).read_text(encoding='utf-8')
            inputs.append((filename, load(content)))
        findings, contracts = [], []
        for filename, data in inputs:
            for contract in data['contracts']:
                found, summary = evaluate(contract, filename)
                findings.extend(found)
                contracts.append(summary)
    except SystemExit as exc:
        return int(exc.code)
    except (InputError, OSError, UnicodeError, ValueError, OverflowError) as exc:
        print('error: {}'.format(exc), file=stderr)
        return 2
    counts = {level + 's': sum(f['severity'] == level for f in findings) for level in ('error', 'warning', 'info')}
    summary = {'files': len(inputs), 'contracts': len(contracts), **counts}
    if args.json:
        print(json.dumps({'findings': findings, 'contracts': contracts, 'summary': summary}, ensure_ascii=True), file=stdout)
    else:
        for f in findings:
            print('{}:{} {} {}: {}'.format(f['file'], f['contract_id'], f['check'], f['severity'], f['message']), file=stdout)
        for c in contracts:
            def display(key):
                return fmt(parse_date(c[key]))
            line = 'SUMMARY {}:{} form={} effective_date={} time_zone={} earnest_money_last_day={}'.format(c['file'], c['contract_id'], c['form'], display('effective_date'), c['time_zone'], display('earnest_money_last_day'))
            if c['earnest_money_raw_day'] != c['earnest_money_last_day']:
                line += ' moved_from=' + c['earnest_money_raw_day']
            if 'additional_earnest_money_last_day' in c:
                line += ' additional_earnest_money_last_day=' + display('additional_earnest_money_last_day')
                if c['additional_earnest_money_raw_day'] != c['additional_earnest_money_last_day']:
                    line += ' moved_from=' + c['additional_earnest_money_raw_day']
            line += ' option_last_day=' + (display('option_last_day') if c['option_last_day'] else 'none')
            if c['other_deadlines']:
                line += ' other_deadlines=' + ', '.join('{}: {}'.format(x['name'], fmt(parse_date(x['date']))) for x in c['other_deadlines'])
            print(line, file=stdout)
    return 1 if counts['errors'] else 0
