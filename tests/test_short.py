import unittest

from wn3pg.short import overlay
from wn3pg.daily import display


class ShortTest(unittest.TestCase):
    def test_display(self):
        row=dict(target='2099-01-01',init='2099-01-01T12:00:00+00:00',offset=0,
                 cutoff='2099-01-01T19:00:00+00:00',model='a',public={'triangle100':80},
                 scores={'triangle100':.5,'free100':.2})
        cache={'result':({row['target']:dict(hrrrLaunch=610,xc60=.1)},[.1,.2,.4,.5])}
        overlay(row,cache)
        self.assertEqual(display(row),dict(triangle100=80,hybrid=50,hrrrLaunch=610))
        self.assertEqual(row['public'],{'triangle100':80})
        del row['short']
        row.update(offset=1,target='2099-01-02')
        cache['result'][0][row['target']]=dict(hrrrLaunch=640)
        overlay(row,cache)
        self.assertEqual(display(row),dict(triangle100=80,hrrrLaunch=640))
        del row['short']
        row['offset']=2
        overlay(row,cache)
        self.assertEqual(display(row),row['public'])
