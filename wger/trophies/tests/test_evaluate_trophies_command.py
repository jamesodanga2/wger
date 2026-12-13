# This file is part of wger Workout Manager.
#
# wger Workout Manager is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# wger Workout Manager is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License

# Standard Library

# Standard Library
from io import StringIO
from unittest.mock import patch

# Django
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError

# wger
from wger.core.tests.base_testcase import WgerTestCase
from wger.trophies.models import Trophy


COMMAND_MODULE = 'wger.trophies.management.commands.evaluate_trophies'
REEVALUATE = f'{COMMAND_MODULE}.TrophyService.reevaluate_trophies'
EVALUATE_USER = f'{COMMAND_MODULE}.TrophyService.evaluate_all_trophies'


class EvaluateTrophiesCommandTestCase(WgerTestCase):
    """
    Tests the evaluate_trophies management command
    """

    def setUp(self):
        super().setUp()
        self.trophy = Trophy.objects.create(
            name='Command Trophy',
            trophy_type=Trophy.TYPE_COUNT,
            checker_class='workout_count_based',
            checker_params={'count': 1},
            is_active=True,
        )

    def run_command(self, *args, verbosity: int = 1) -> tuple[str, str]:
        out = StringIO()
        err = StringIO()
        call_command('evaluate_trophies', *args, verbosity=verbosity, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_an_option_is_required(self):
        with self.assertRaisesMessage(CommandError, 'Please specify --user, --trophy, or --all'):
            self.run_command()

    def test_unknown_user(self):
        with self.assertRaisesMessage(CommandError, 'User "nobody" does not exist'):
            self.run_command('--user', 'nobody')

    def test_user_evaluates_all_trophies_of_that_user(self):
        user_trophy = type('UserTrophy', (), {'trophy': self.trophy})()
        with (
            patch(EVALUATE_USER, return_value=[user_trophy]) as evaluate,
            patch(REEVALUATE) as reevaluate,
        ):
            out, _ = self.run_command('--user', 'admin', verbosity=2)

        evaluate.assert_called_once_with(User.objects.get(username='admin'))
        reevaluate.assert_not_called()
        self.assertIn('Evaluating trophies for user: admin', out)
        self.assertIn('Awarded trophy "Command Trophy" to admin', out)
        self.assertIn('Evaluation complete: 1 trophy(ies) awarded', out)

    def test_trophy_reevaluates_that_trophy_for_all_users(self):
        results = {'users_checked': 5, 'trophies_awarded': 2}
        with patch(REEVALUATE, return_value=results) as reevaluate:
            out, _ = self.run_command('--trophy', str(self.trophy.pk))

        reevaluate.assert_called_once_with(trophy_ids=[self.trophy.pk], user_ids=None)
        self.assertIn('Evaluating trophy "Command Trophy" for all users', out)
        self.assertIn('Users checked: 5', out)
        self.assertIn('Trophies awarded: 2', out)

    def test_unknown_trophy(self):
        with self.assertRaisesMessage(CommandError, 'Trophy with ID 99999 does not exist'):
            self.run_command('--trophy', '99999')

    def test_all_reevaluates_all_trophies_for_all_users(self):
        results = {'users_checked': 3, 'trophies_awarded': 0}
        with patch(REEVALUATE, return_value=results) as reevaluate:
            out, _ = self.run_command('--all')

        reevaluate.assert_called_once_with(trophy_ids=None, user_ids=None)
        self.assertIn('Evaluating all trophies for all users', out)
        self.assertIn('Users checked: 3', out)

    def test_force_reevaluate_makes_the_same_call_as_all(self):
        results = {'users_checked': 3, 'trophies_awarded': 0}
        with patch(REEVALUATE, return_value=results) as reevaluate:
            out_all, _ = self.run_command('--all')
            out_force, _ = self.run_command('--all', '--force-reevaluate')

        self.assertEqual(reevaluate.call_args_list[0], reevaluate.call_args_list[1])
        self.assertEqual(out_all, out_force)

    def test_force_reevaluate_alone_is_rejected(self):
        with self.assertRaisesMessage(CommandError, 'Please specify --user, --trophy, or --all'):
            self.run_command('--force-reevaluate')

    def test_verbosity_zero_prints_nothing(self):
        results = {'users_checked': 3, 'trophies_awarded': 0}
        with patch(REEVALUATE, return_value=results), patch(EVALUATE_USER, return_value=[]):
            self.assertEqual(self.run_command('--all', verbosity=0)[0], '')
            self.assertEqual(self.run_command('--user', 'admin', verbosity=0)[0], '')

    def test_force_reevaluate_prints_a_deprecation_warning(self):
        results = {'users_checked': 3, 'trophies_awarded': 0}
        with patch(REEVALUATE, return_value=results):
            _, err = self.run_command('--all', '--force-reevaluate')
            _, err_without = self.run_command('--all')

        self.assertIn('--force-reevaluate is deprecated and has no effect', err)
        self.assertEqual(err_without, '')

    def test_user_and_trophy_cannot_be_combined(self):
        with patch(REEVALUATE) as reevaluate, patch(EVALUATE_USER) as evaluate:
            with self.assertRaisesMessage(CommandError, '--user and --trophy cannot be combined'):
                self.run_command('--user', 'admin', '--trophy', str(self.trophy.pk))

        reevaluate.assert_not_called()
        evaluate.assert_not_called()

    def test_user_and_trophy_zero_cannot_be_combined(self):
        with patch(EVALUATE_USER) as evaluate:
            with self.assertRaisesMessage(CommandError, '--user and --trophy cannot be combined'):
                self.run_command('--user', 'admin', '--trophy', '0')

        evaluate.assert_not_called()
