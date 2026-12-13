#  This file is part of wger Workout Manager <https://github.com/wger-project>.
#  Copyright (C) 2013 - 2021 wger Team
#
#  wger Workout Manager is free software: you can redistribute it and/or modify
#  it under the terms of the GNU Affero General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  wger Workout Manager is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU Affero General Public License for more details.
#
#  You should have received a copy of the GNU Affero General Public License
#  along with this program.  If not, see <http://www.gnu.org/licenses/>.

# Standard Library
from datetime import timedelta

# Django
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import (
    BaseCommand,
    CommandError,
)
from django.db.models import QuerySet
from django.utils import timezone

# Third Party
from tqdm import tqdm

# wger
from wger.trophies.services.statistics import UserStatisticsService


class Command(BaseCommand):
    """
    Recalculate user statistics from workout history.

    This command performs a full recalculation of UserStatistics for
    specified users by analyzing their complete workout history.
    """

    help = 'Recalculate user statistics from workout history'

    def add_arguments(self, parser):
        parser.add_argument(
            '--user',
            type=str,
            dest='username',
            help='Username of the user to recalculate statistics for',
        )

        parser.add_argument(
            '--all',
            action='store_true',
            dest='all',
            default=False,
            help='Recalculate statistics for all users',
        )

        parser.add_argument(
            '--active-only',
            action='store_true',
            dest='active_only',
            default=False,
            help='Only process users who logged in recently (with --all)',
        )

    def handle(self, **options):
        """
        Process the statistics recalculation based on provided options.
        """
        verbosity = int(options['verbosity'])
        username = options['username']
        recalculate_all = options['all']
        active_only = options['active_only']

        # Validate that at least one option is provided
        if not username and not recalculate_all:
            raise CommandError('Please specify --user or --all. See help for details.')

        if username:
            self._recalculate_user(username, verbosity)
        else:
            self._recalculate_all(active_only, verbosity)

    def _recalculate_user(self, username: str, verbosity: int) -> None:
        """
        Recalculate the statistics of one user
        """
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            raise CommandError(f'User "{username}" does not exist')

        if verbosity >= 1:
            self.stdout.write(f'Recalculating statistics for user: {username}')

        stats = UserStatisticsService.update_statistics(user)

        if verbosity >= 2:
            self.stdout.write(
                self.style.SUCCESS(
                    f'\n✓ Statistics updated:\n'
                    f'  Total workouts: {stats.total_workouts}\n'
                    f'  Total weight lifted: {stats.total_weight_lifted} kg\n'
                    f'  Current streak: {stats.current_streak} days\n'
                    f'  Longest streak: {stats.longest_streak} days\n'
                    f'  Weekend streak: {stats.weekend_workout_streak} weekends'
                )
            )

        if verbosity >= 1:
            self.stdout.write(self.style.SUCCESS(f'\nRecalculation complete for {username}'))

    def _select_users(self, active_only: bool) -> tuple[QuerySet[User], str]:
        """
        All users, or only those who logged in recently with active_only

        Returns the users and the header line describing the selection.
        """
        users = User.objects.all()
        if not active_only:
            return users, 'Recalculating statistics for all users'

        inactive_days = settings.WGER_SETTINGS.get('TROPHIES_INACTIVE_USER_DAYS', 30)
        inactive_threshold = timezone.now() - timedelta(days=inactive_days)
        header = (
            f'Recalculating statistics for active users (logged in within {inactive_days} days)'
        )
        return users.filter(last_login__gte=inactive_threshold), header

    def _recalculate_all(self, active_only: bool, verbosity: int) -> None:
        """
        Recalculate the statistics of all (or all active) users and print a summary
        """
        users, header = self._select_users(active_only)
        if verbosity >= 1:
            self.stdout.write(header)

        total_users = users.count()
        processed = 0
        errors = 0

        with tqdm(total=total_users, unit='B', unit_scale=True) as pbar:
            for user in users:
                try:
                    UserStatisticsService.update_statistics(user)
                    processed += 1

                    if verbosity >= 2:
                        self.stdout.write(self.style.SUCCESS(f'✓ Processed: {user.username}'))
                    elif verbosity >= 1:
                        pbar.update(1)

                except Exception as e:
                    errors += 1
                    if verbosity >= 1:
                        self.stdout.write(
                            self.style.ERROR(f'✗ Error processing {user.username}: {str(e)}')
                        )

        if verbosity >= 1:
            self.stdout.write(
                self.style.SUCCESS(
                    f'\nRecalculation complete:\n'
                    f'  Total users: {total_users}\n'
                    f'  Processed: {processed}\n'
                    f'  Errors: {errors}'
                )
            )
