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

# Full names of the gym permissions (see Gym.Meta.permissions), as used by
# user.has_perm() and PermissionRequiredMixin.permission_required

# Trainer: can see the users of their gym
GYM_TRAINER = 'gym.gym_trainer'

# Admin: can manage the users of their gym
MANAGE_GYM = 'gym.manage_gym'

# Admin: can administrate all gyms of the installation
MANAGE_ALL_GYMS = 'gym.manage_gyms'
