# -*- coding: utf-8 -*-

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

# Codenames of the gym permissions, as declared in Gym.Meta.permissions and
# looked up with Permission.objects.get(codename=...)

# Trainer: can see the users of their gym
GYM_TRAINER_CODENAME = 'gym_trainer'

# Admin: can manage the users of their gym
MANAGE_GYM_CODENAME = 'manage_gym'

# Admin: can administrate all gyms of the installation
MANAGE_ALL_GYMS_CODENAME = 'manage_gyms'

# Full names, as used by user.has_perm() and PermissionRequiredMixin.permission_required
GYM_TRAINER = f'gym.{GYM_TRAINER_CODENAME}'
MANAGE_GYM = f'gym.{MANAGE_GYM_CODENAME}'
MANAGE_ALL_GYMS = f'gym.{MANAGE_ALL_GYMS_CODENAME}'
