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
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

# Django
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

# wger
from wger.core.tests.base_testcase import WgerTestCase


UPDATE_STATISTICS = (
    'wger.trophies.management.commands.recalculate_statistics.'
    'UserStatisticsService.update_statistics'
)


class RecalculateStatisticsCommandTestCase(WgerTestCase):
    """
    Tests the recalculate_statistics management command
    """

    def run_command(self, *args, verbosity: int = 1) -> str:
        out = StringIO()
        call_command(
            'recalculate_statistics', *args, verbosity=verbosity, stdout=out, stderr=StringIO()
        )
        return out.getvalue()

    def test_an_option_is_required(self):
        with self.assertRaisesMessage(CommandError, 'Please specify --user or --all'):
            self.run_command()

    def test_unknown_user(self):
        with self.assertRaisesMessage(CommandError, 'User "nobody" does not exist'):
            self.run_command('--user', 'nobody')

    def test_single_user(self):
        out = self.run_command('--user', 'admin', verbosity=2)

        self.assertIn('Recalculating statistics for user: admin', out)
        self.assertIn('Total workouts:', out)
        self.assertIn('Recalculation complete for admin', out)

    def test_verbosity_zero_prints_nothing(self):
        with patch(UPDATE_STATISTICS):
            self.assertEqual(self.run_command('--user', 'admin', verbosity=0), '')
            self.assertEqual(self.run_command('--all', verbosity=0), '')

    def test_single_user_only_updates_that_user(self):
        with patch(UPDATE_STATISTICS) as update:
            self.run_command('--user', 'admin')

        update.assert_called_once_with(User.objects.get(username='admin'))

    def test_all_users(self):
        with patch(UPDATE_STATISTICS) as update:
            out = self.run_command('--all')

        total = User.objects.count()
        self.assertEqual(update.call_count, total)
        self.assertIn('Recalculating statistics for all users', out)
        self.assertIn(f'Total users: {total}', out)
        self.assertIn(f'Processed: {total}', out)
        self.assertIn('Errors: 0', out)

    def test_active_only_skips_users_without_a_recent_login(self):
        User.objects.update(last_login=timezone.now() - timedelta(days=365))
        active = User.objects.get(username='test')
        active.last_login = timezone.now()
        active.save()

        with patch(UPDATE_STATISTICS) as update:
            out = self.run_command('--all', '--active-only')

        update.assert_called_once_with(active)
        self.assertIn('Recalculating statistics for active users', out)
        self.assertIn('Total users: 1', out)

    def test_failing_user_is_counted_and_does_not_stop_the_run(self):
        failing = User.objects.get(username='admin')

        def update(user):
            if user == failing:
                raise ValueError('boom')

        with patch(UPDATE_STATISTICS, side_effect=update) as mock_update:
            out = self.run_command('--all')

        total = User.objects.count()
        self.assertEqual(mock_update.call_count, total)
        self.assertIn('Error processing admin: boom', out)
        self.assertIn(f'Processed: {total - 1}', out)
        self.assertIn('Errors: 1', out)
