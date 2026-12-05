import io
import json
import unittest
from datetime import date
from pathlib import Path

from trec_days_check.checker import evaluate, load
from trec_days_check.cli import main
from trec_days_check.deadlines import money_day
from trec_days_check.holidays import holidays


class Tests(unittest.TestCase):
    def contract(self, **kwargs):
        return {'id': 'test', 'effective_date': '2026-01-22', **kwargs}

    def eval(self, **kwargs):
        contract = self.contract(**kwargs)
        load(json.dumps({'contracts': [contract]}))
        return evaluate(contract, 'input')

    def run_cli(self, args, source=''):
        out, err = io.StringIO(), io.StringIO()
        code = main(args, io.StringIO(source), out, err)
        return code, out.getvalue(), err.getvalue()

    def test_legal_holiday_sets_2026_2027_2028(self):
        expected = {
            2026: '01-01 01-19 02-16 05-25 06-19 07-04 09-07 11-11 11-26 11-27 12-25',
            2027: '01-01 01-18 02-15 05-31 06-19 07-04 09-06 11-11 11-25 11-26 12-25',
            2028: '01-01 01-17 02-21 05-29 06-19 07-04 09-04 11-11 11-23 11-24 12-25'}
        for year, values in expected.items():
            self.assertEqual({str(d) for d in holidays(year)}, {f'{year}-{v}' for v in values.split()})
            for value in '03-02 04-21 08-27 12-24 12-26'.split():
                self.assertNotIn(date.fromisoformat(f'{year}-{value}'), holidays(year))
        self.assertEqual(holidays(2026)[date(2026, 1, 19)]['section'], '(a)(2)')
        self.assertNotIn(date(2027, 1, 19), holidays(2027))
        self.assertEqual(holidays(2027, False)[date(2027, 1, 19)]['section'], '(b)(1)')
        self.assertNotIn(date(2026, 7, 3), holidays(2026))
        found, _ = self.eval(effective_date='2026-01-16')
        self.assertFalse(any('Confederate Heroes Day' in f['message'] for f in found))

    def test_money_day_roll_forward_cases(self):
        cases = [('2026-12-18','2026-12-21'), ('2026-01-22','2026-01-26'), ('2026-12-23','2026-12-28'), ('2026-11-23','2026-11-30'), ('2026-06-16','2026-06-22'), ('2026-07-01','2026-07-06'), ('2026-09-04','2026-09-08'), ('2027-01-15','2027-01-19'), ('2026-12-22','2026-12-28'), ('2026-12-29','2027-01-04')]
        for start, end in cases:
            with self.subTest(start=start):
                findings, summary = self.eval(effective_date=start)
                self.assertEqual(summary['earnest_money_last_day'], end)
                if start == '2026-12-29':
                    self.assertEqual(list(summary['legal_holidays_by_year']), ['2026', '2027'])
                if start == '2026-12-23':
                    self.assertTrue(any(f['check'] == 'holidays' and f['severity'] == 'info' and '2026-12-26' in f['message'] and 'Day after Christmas' in f['message'] and '(b)(8)' in f['message'] for f in findings))
                if start == '2027-01-15':
                    self.assertTrue(any(f['check'] == 'holidays' and f['severity'] == 'info' and '2027-01-19' in f['message'] and 'Confederate Heroes Day' in f['message'] for f in findings))
                if start == '2026-07-01':
                    self.assertTrue(any(f['check'] == 'money-day' and f['severity'] == 'info' and 'Saturday, Independence Day' in f['message'] for f in findings))
                if start == '2026-11-23':
                    self.assertEqual(len(money_day(date.fromisoformat(start), 3)[2]), 4)
        self.assertEqual(str(money_day(date(2026, 7, 4), 0)[1]), '2026-07-06')

    def test_excluded_state_holidays_stay_put(self):
        for start, end, name, section in [('2026-12-21','2026-12-24','Christmas Eve','(b)(7)'), ('2026-02-27','2026-03-02','Texas Independence Day','(b)(2)'), ('2026-04-18','2026-04-21','San Jacinto Day','(b)(3)'), ('2026-08-24','2026-08-27','Lyndon Baines Johnson Day','(b)(5)')]:
            found, summary = self.eval(effective_date=start)
            self.assertEqual(summary['earnest_money_last_day'], end)
            self.assertTrue(any(name in f['message'] and section in f['message'] for f in found))

    def test_additional_earnest_money_roll_and_events(self):
        for on, error in [('2026-01-26', False), ('2026-01-27', True)]:
            found, summary = self.eval(additional_earnest_money_days=3, events=[{'type':'additional_earnest_money_delivered','on':on}])
            self.assertEqual(summary['additional_earnest_money_last_day'], '2026-01-26')
            self.assertTrue(any('Additional earnest money computed' in f['message'] for f in found))
            self.assertEqual(any(f['severity'] == 'error' and '5.C' in f['message'] for f in found), error)
        found, _ = self.eval(events=[{'type':'additional_earnest_money_delivered','on':'2026-01-22'}])
        self.assertTrue(any(f['severity'] == 'warning' for f in found))

    def test_option_day_never_rolls_and_compares_money_day(self):
        cases = [
            ('2026-01-22', 10, '2026-02-01', '2026-02-01 (Sunday)', '2026-01-26'),
            ('2026-09-04', 3, '2026-09-07', "2026-09-07 (Monday, Labor Day (Tex. Gov't Code 662.003(a)(6)))", '2026-09-08'),
        ]
        for start, count, option, option_detail, money in cases:
            found, summary = self.eval(effective_date=start, option_days=count)
            self.assertEqual(summary['option_last_day'], option)
            self.assertTrue(any(
                f['check'] == 'option-day'
                and f['severity'] == 'info'
                and option_detail in f['message']
                and money in f['message']
                and 'the option deadline did not move; the money deadline did' in f['message']
                for f in found
            ))
        found, _ = self.eval(effective_date='2026-12-01', option_days=10)
        self.assertFalse(any(f['check'] == 'option-day' and f['severity'] == 'info' for f in found))

    def test_termination_notice_time_and_date_boundaries(self):
        for on, at, error in [('2026-12-11','16:59',False), ('2026-12-11','17:00',False), ('2026-12-11','17:01',True), ('2026-12-12','09:00',True)]:
            found, _ = self.eval(effective_date='2026-12-01', option_days=10, events=[{'type':'termination_notice','on':on,'at':at}])
            self.assertEqual(any(f['severity'] == 'error' for f in found), error)
        for on, error in [('2026-02-01',False), ('2026-02-02',True)]:
            found, _ = self.eval(option_days=10, events=[{'type':'termination_notice','on':on,'at':'17:00'}])
            self.assertEqual(any(f['severity'] == 'error' for f in found), error)
        for extra in ({}, {'option_days': 0}):
            found, _ = self.eval(events=[{'type':'termination_notice','on':'2026-01-22','at':'17:00'}], **extra)
            self.assertTrue(any(f['severity'] == 'error' for f in found))

    def test_deliveries_and_paragraph_5d_warnings(self):
        for kind in ('earnest_money_delivered', 'option_fee_delivered'):
            for on, late in [('2026-01-21',False), ('2026-01-26',False), ('2026-01-27',True)]:
                found, _ = self.eval(option_days=10, option_fee_amount='1', events=[{'type':kind,'on':on}])
                self.assertEqual(any(f['check']=='money-day' and f['severity']=='error' for f in found), late)
                if late:
                    message = next(f['message'] for f in found if f['check']=='money-day' and f['severity']=='error')
                    wording = ('5.C: Seller may terminate or exercise paragraph 15 remedies by notice before Buyer delivers earnest money'
                               if kind == 'earnest_money_delivered' else
                               '5.D: no unrestricted right to terminate under paragraph 5')
                    self.assertIn(wording, message)
                    self.assertIn('computed from rule; not legal advice', message)
                if kind == 'option_fee_delivered':
                    self.assertEqual(any(f['check']=='option-day' and f['severity']=='warning' for f in found), late)
                    if late:
                        warning = next(f['message'] for f in found if f['check']=='option-day' and f['severity']=='warning')
                        self.assertIn('5.D: no unrestricted right to terminate under paragraph 5; computed from rule; not legal advice', warning)
                        self.assertIn('option_fee_delivered late', warning)
        for amount in (None, '0', '0.00', '$0.00'):
            extra = {} if amount is None else {'option_fee_amount':amount}
            found, _ = self.eval(option_days=1, events=[{'type':'option_fee_delivered','on':'2026-01-22'}], **extra)
            self.assertTrue(any('option_fee_amount missing or zero' in f['message'] for f in found))
        code, out, _ = self.run_cli(['--json','-'], json.dumps({'contracts':[self.contract(option_days=1)]}))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['summary']['warnings'], 1)
        found, _ = self.eval(option_days=0, events=[{'type':'option_fee_delivered','on':'2026-01-27'}])
        self.assertTrue(any(f['severity']=='error' for f in found))
        self.assertFalse(any(f['check']=='option-day' and f['severity']=='warning' for f in found))
        found, _ = self.eval(option_days=1, option_fee_amount='1', events=[{'type':'option_fee_delivered','on':'2026-01-27'},{'type':'option_fee_delivered','on':'2026-01-26'}])
        self.assertTrue(any(f['severity']=='error' for f in found))
        self.assertFalse(any(f['severity']=='warning' for f in found))

    def test_stated_date_comparisons(self):
        for stated, count in [({'earnest_money_last_day':'2026-01-26','option_last_day':'2026-02-01'},0), ({'earnest_money_last_day':'2026-01-25'},1), ({'option_last_day':'2026-02-02'},1)]:
            found, _ = self.eval(option_days=10, stated=stated)
            errors = [f for f in found if f['severity']=='error']
            self.assertEqual(len(errors), count)
            if count:
                self.assertIn(next(iter(stated.values())), errors[0]['message'])
                self.assertIn('2026-01-26' if 'earnest_money_last_day' in stated else '2026-02-01', errors[0]['message'])
        found, _ = self.eval(option_days=0, stated={'option_last_day':'2026-01-22'})
        self.assertTrue(any(f['severity']=='error' for f in found))

    def test_other_deadlines_and_non_20_19_form(self):
        found, summary = self.eval(form='20-18', effective_date='2026-12-01', other_deadlines=[{'name':'title commitment','days':20},{'name':'Sunday','days':5}])
        self.assertEqual(summary['earnest_money_last_day'], '2026-12-04')
        self.assertEqual([x['date'] for x in summary['other_deadlines']], ['2026-12-21','2026-12-06'])
        other_findings = [f for f in found if f['check'] == 'other-days']
        self.assertEqual(len(other_findings), 2)
        for finding, expected in zip(other_findings, ['title commitment: 2026-12-21 (Monday)', 'Sunday: 2026-12-06 (Sunday)']):
            self.assertEqual(finding['severity'], 'info')
            self.assertIn(expected, finding['message'])
            self.assertIn('the contract text has no roll-forward for this item', finding['message'])
            self.assertIn('the Texas REALTORS FAQ says the rest of the contract deadlines do not change', finding['message'])
        self.assertTrue(any(f['check'] == 'form' and f['severity'] == 'info' and '20-19' in f['message'] for f in found))
        self.assertFalse(any(f['severity'] == 'error' for f in found))

    def test_cli_samples_text_and_json_output(self):
        for path, expected in [('samples/valid.json',0), ('samples/bad.json',1)]:
            for flags in ([], ['--json']):
                code, out, err = self.run_cli(flags + [path])
                self.assertEqual((code, err), (expected, ''))
                self.assertNotIn('in default', out.lower())
                if flags:
                    data = json.loads(out)
                    if not expected:
                        self.assertEqual((data['summary']['errors'], data['summary']['warnings']), (0, 0))
                else:
                    self.assertRegex(out, r'\((Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\)')
                    if not expected:
                        self.assertNotIn(' warning:', out)
                        self.assertNotIn(' error:', out)
        self.assertEqual(self.run_cli(['-'], '{"contracts": []}')[0], 0)

    def test_cli_exit_2_missing_options_and_schema_errors(self):
        bad_contracts = [
            {'effective_date':'2026-01-01'}, {'id':'test'}, self.contract(id='bad id'), self.contract(effective_date=None), self.contract(effective_date='2026-02-30'), self.contract(effective_date='9999-12-30'), self.contract(time_zone='ET'), self.contract(earnest_money_days=-1), self.contract(option_days=True), self.contract(form=None), self.contract(option_fee_amount='-5'), self.contract(events=[{'type':'unknown','on':'2026-01-01'}]), self.contract(events=[{'type':'termination_notice','on':'2026-01-01'}]), self.contract(events=[{'type':'termination_notice','on':'2026-01-01','at':'25:00'}]), self.contract(events=[{'type':'termination_notice','on':'2026-01-01','at':'24:00'}]), self.contract(stated={'additional_earnest_money_last_day':'2026-01-01'}), self.contract(other_deadlines=[{'name':'x'}]), self.contract(unknown=1)]
        cases = [([], ''), (['--bad'], ''), (['missing-file'], ''), (['-','-'], ''), (['-'],'{'), (['-'],'{"contracts":[],"contracts":[]}'), (['-'],'{"contracts":[],"other":1}'), (['-'],json.dumps({'contracts':[self.contract(),self.contract()]}))]
        cases += [(['-'], json.dumps({'contracts':[c]})) for c in bad_contracts]
        for key in ('time_zone', 'earnest_money_days', 'additional_earnest_money_days', 'option_fee_amount', 'other_deadlines', 'events', 'stated'):
            cases.append((['-'], json.dumps({'contracts':[self.contract(**{key: None})]})))
        cases.append((['samples/valid.json', '-'], '{'))
        cases.append((['--js', 'samples/valid.json'], ''))
        for contract in (self.contract(form='\ud800'),
                         self.contract(other_deadlines=[{'name':'\udfff', 'days':1}])):
            for args in (['-'], ['--json', '-']):
                cases.append((args, json.dumps({'contracts': [contract]})))
        for args, source in cases:
            with self.subTest(args=args, source=source):
                code, out, err = self.run_cli(args, source)
                self.assertEqual(code, 2)
                self.assertEqual(out, '')
                self.assertTrue(err)

        raw = b'{"contracts":[{"id":"test","effective_date":"2026-01-01","form":"\xff"}]}'
        stdin = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8', errors='surrogateescape')
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main(['--json', '-'], stdin, out, err), 2)
        self.assertEqual(out.getvalue(), '')
        self.assertTrue(err.getvalue())


if __name__ == '__main__':
    unittest.main()
