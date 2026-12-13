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
# You should have received a copy of the GNU Affero General Public License
#

# Standard Library
import csv
import datetime
import logging

# Django
from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
)
from django.contrib.auth.models import (
    User,
)
from django.http.response import (
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseRedirect,
)
from django.shortcuts import (
    get_object_or_404,
    render,
)
from django.urls import (
    reverse,
    reverse_lazy,
)
from django.utils.text import slugify
from django.utils.translation import (
    gettext as _,
    gettext_lazy,
)
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    UpdateView,
)

# Third Party
from allauth.account.models import EmailAddress
from crispy_forms.helper import FormHelper
from crispy_forms.layout import (
    ButtonHolder,
    Layout,
    Submit,
)

# wger
from wger.config.models import GymConfig as GlobalGymConfig
from wger.gym.forms import (
    GymUserAddForm,
    GymUserPermissionForm,
)
from wger.gym.helpers import (
    add_gym_roles,
    clear_gym_roles,
    get_gym_roles,
    get_permission_list,
    holds_gym_permission,
    is_any_gym_admin,
    is_same_gym,
    outranks,
    sanitize_csv_cell,
)
from wger.gym.models import (
    Gym,
    GymAdminConfig,
    GymUserConfig,
)
from wger.gym.permissions import (
    GYM_TRAINER,
    MANAGE_ALL_GYMS,
    MANAGE_ALL_GYMS_CODENAME,
    MANAGE_GYM,
)
from wger.utils.generic_views import (
    WgerDeleteMixin,
    WgerFormMixin,
    WgerMultiplePermissionRequiredMixin,
)
from wger.utils.helpers import password_generator


logger = logging.getLogger(__name__)


class GymListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    """
    Overview of all available gyms
    """

    model = Gym
    permission_required = MANAGE_ALL_GYMS
    template_name = 'gym/list.html'

    def get_context_data(self, **kwargs):
        """
        Pass other info to the template
        """
        context = super(GymListView, self).get_context_data(**kwargs)
        context['global_gym_config'] = GlobalGymConfig.objects.all().first()
        return context


class GymUserListView(LoginRequiredMixin, WgerMultiplePermissionRequiredMixin, ListView):
    """
    Overview of all users for a specific gym
    """

    model = User
    permission_required = (MANAGE_GYM, GYM_TRAINER, MANAGE_ALL_GYMS)
    template_name = 'gym/member_list.html'

    def dispatch(self, request, *args, **kwargs):
        """
        Only managers and trainers for this gym can access the members
        """
        if request.user.has_perm(MANAGE_ALL_GYMS) or (
            (request.user.has_perm(MANAGE_GYM) or request.user.has_perm(GYM_TRAINER))
            and request.user.userprofile.gym_id == int(self.kwargs['pk'])
        ):
            return super(GymUserListView, self).dispatch(request, *args, **kwargs)
        return HttpResponseForbidden()

    def get_queryset(self):
        """
        Return a list with the users, not really a queryset.
        """
        out = {'admins': [], 'members': []}

        for u in Gym.objects.get_members(self.kwargs['pk']).select_related('usercache'):
            out['members'].append({'obj': u, 'last_log': u.usercache.last_activity})

        # admins list
        for u in Gym.objects.get_admins(self.kwargs['pk']):
            out['admins'].append(
                {
                    'obj': u,
                    'perms': {
                        'manage_gym': u.has_perm(MANAGE_GYM),
                        'manage_gyms': u.has_perm(MANAGE_ALL_GYMS),
                        'gym_trainer': u.has_perm(GYM_TRAINER),
                        'any_admin': is_any_gym_admin(u),
                    },
                }
            )
        return out

    def get_context_data(self, **kwargs):
        """
        Pass other info to the template
        """
        context = super(GymUserListView, self).get_context_data(**kwargs)
        context['gym'] = Gym.objects.get(pk=self.kwargs['pk'])
        context['admin_count'] = len(context['object_list']['admins'])
        context['user_count'] = len(context['object_list']['members'])
        context['user_table'] = {
            'keys': [_('ID'), _('Username'), _('Name'), _('Last activity')],
            'users': context['object_list']['members'],
        }
        return context


class GymAddView(WgerFormMixin, LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    """
    View to add a new gym
    """

    model = Gym
    fields = ('name', 'phone', 'email', 'owner', 'zip_code', 'city', 'street')
    title = gettext_lazy('Add new gym')
    permission_required = 'gym.add_gym'


@login_required
def gym_new_user_info(request):
    """
    Shows info about a newly created user
    """
    if not request.user.is_authenticated:
        return HttpResponseForbidden()

    if not request.session.get('gym.user'):
        return HttpResponseRedirect(reverse('gym:gym:list'))

    if not request.user.has_perm(MANAGE_ALL_GYMS) and not request.user.has_perm(MANAGE_GYM):
        return HttpResponseForbidden()

    context = {
        'new_user': get_object_or_404(User, pk=request.session['gym.user']['user_pk']),
        'password': request.session['gym.user']['password'],
    }
    return render(request, 'gym/new_user.html', context)


@login_required
def gym_new_user_info_export(request):
    """
    Exports the info of newly created user
    """
    if not request.user.is_authenticated:
        return HttpResponseForbidden()

    if not request.session.get('gym.user'):
        return HttpResponseRedirect(reverse('gym:gym:list'))

    if not request.user.has_perm(MANAGE_ALL_GYMS) and not request.user.has_perm(MANAGE_GYM):
        return HttpResponseForbidden()

    new_user = get_object_or_404(User, pk=request.session['gym.user']['user_pk'])
    new_username = new_user.username
    password = request.session['gym.user']['password']

    # Crease CSV 'file'
    response = HttpResponse(content_type='text/csv')
    writer = csv.writer(response)
    writer.writerow([_('Username'), _('First name'), _('Last name'), _('Gym'), _('Password')])
    writer.writerow(
        [
            sanitize_csv_cell(value)
            for value in [
                new_username,
                new_user.first_name,
                new_user.last_name,
                new_user.userprofile.gym.name,
                password,
            ]
        ]
    )

    # Send the data to the browser
    today = datetime.date.today()
    filename = 'User-data-{t.year}-{t.month:02d}-{t.day:02d}-{user}.csv'.format(
        t=today, user=new_username
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    response['Content-Length'] = len(response.content)
    return response


def reset_user_password(request, user_pk):
    """
    Resets the password of the selected user to random password

    GET only renders a confirmation form: resetting a password is a state
    change and must go through Django's CSRF protection, which only applies
    to unsafe HTTP methods (e.g. POST), not GET.
    """

    user = get_object_or_404(User, pk=user_pk)

    if not request.user.is_authenticated:
        return HttpResponseForbidden()

    if not request.user.has_perm(MANAGE_ALL_GYMS) and not request.user.has_perm(MANAGE_GYM):
        return HttpResponseForbidden()

    if request.user.has_perm(MANAGE_GYM) and not is_same_gym(request.user, user):
        return HttpResponseForbidden()

    if not outranks(request.user, user):
        return HttpResponseForbidden()

    if request.method != 'POST':
        form = forms.Form()
        form.helper = FormHelper()
        form.helper.form_method = 'post'
        form.helper.form_action = request.path
        form.helper.layout = Layout(
            ButtonHolder(
                Submit('submit', _('Yes, reset the password'), css_class='btn-warning btn-block')
            )
        )
        return render(
            request,
            'confirm.html',
            {
                'title': _('Reset the password for this user?'),
                'confirm_message': str(user),
                'form': form,
            },
        )

    password = password_generator()
    user.set_password(password)
    user.save()

    context = {'mod_user': user, 'password': password}
    return render(request, 'gym/reset_user_password.html', context)


def gym_permissions_user_edit(request, user_pk):
    """
    Edits the permissions of a gym member
    """
    member = get_object_or_404(User, pk=user_pk)
    user = request.user

    if not user.is_authenticated:
        return HttpResponseForbidden()

    if not user.has_perm(MANAGE_ALL_GYMS) and not user.has_perm(MANAGE_GYM):
        return HttpResponseForbidden()

    if user.has_perm(MANAGE_GYM) and not is_same_gym(user, member):
        return HttpResponseForbidden()

    # Saving removes all gym roles, so the member must not hold one the user can't grant
    if not user.has_perm(MANAGE_ALL_GYMS) and holds_gym_permission(
        member, MANAGE_ALL_GYMS_CODENAME
    ):
        return HttpResponseForbidden()

    # Calculate available user permissions
    form_group_permission = get_permission_list(user)

    if request.method == 'POST':
        form = GymUserPermissionForm(available_roles=form_group_permission, data=request.POST)

        if form.is_valid():
            clear_gym_roles(member)
            add_gym_roles(member, form.cleaned_data['role'])

            return HttpResponseRedirect(
                reverse('gym:gym:user-list', kwargs={'pk': member.userprofile.gym.pk})
            )
    else:
        form = GymUserPermissionForm(
            initial={'role': get_gym_roles(member)}, available_roles=form_group_permission
        )

    # Set form action to absolute path
    form.helper.form_action = request.path

    context = {'title': member.get_full_name(), 'form': form, 'submit_text': 'Save'}

    return render(request, 'form.html', context)


class GymAddUserView(
    WgerFormMixin,
    LoginRequiredMixin,
    WgerMultiplePermissionRequiredMixin,
    CreateView,
):
    """
    View to add a user to a new gym
    """

    model = User
    title = gettext_lazy('Add user to gym')
    success_url = reverse_lazy('gym:gym:new-user-data')
    permission_required = (MANAGE_GYM, MANAGE_ALL_GYMS)
    form_class = GymUserAddForm

    def get_initial(self):
        """
        Pre-select the 'user' role
        """
        return {'role': ['user']}

    def dispatch(self, request, *args, **kwargs):
        """
        Only managers for this gym can add new members
        """
        if not request.user.is_authenticated:
            return HttpResponseForbidden()

        if not request.user.has_perm(MANAGE_ALL_GYMS) and not request.user.has_perm(MANAGE_GYM):
            return HttpResponseForbidden()

        # Gym managers can edit their own gym only, general gym managers
        # can edit all gyms
        if (
            request.user.has_perm(MANAGE_GYM)
            and not request.user.has_perm(MANAGE_ALL_GYMS)
            and request.user.userprofile.gym_id != int(self.kwargs['gym_pk'])
        ):
            return HttpResponseForbidden()

        return super(GymAddUserView, self).dispatch(request, *args, **kwargs)

    def get_form(self):
        """
        Set available user permissions
        """
        form = self.form_class(
            available_roles=get_permission_list(self.request.user), **self.get_form_kwargs()
        )
        form.helper = FormHelper()
        form.helper.form_id = slugify(self.request.path)
        form.helper.form_method = 'post'
        form.helper.form_action = self.request.path
        form.helper.add_input(Submit('submit', self.submit_text, css_class='btn-success btn-block'))
        form.helper.form_class = 'wger-form'
        return form

    def form_valid(self, form):
        """
        Create the user, set the user permissions and gym
        """
        gym = Gym.objects.get(pk=self.kwargs['gym_pk'])
        password = password_generator()
        user = User.objects.create_user(
            form.cleaned_data['username'], form.cleaned_data['email'], password
        )
        user.first_name = form.cleaned_data['first_name']
        user.last_name = form.cleaned_data['last_name']
        form.instance = user

        # Update profile
        user.userprofile.gym = gym
        user.userprofile.birthdate = form.cleaned_data['birthdate']
        user.userprofile.save()

        # Register the email with allauth so the member can log in by email
        # and receive a confirmation link
        if user.email:
            EmailAddress.objects.add_email(self.request, user, user.email, confirm=True)

        add_gym_roles(user, form.cleaned_data['role'])

        self.request.session['gym.user'] = {'user_pk': user.pk, 'password': password}

        # Create config
        if is_any_gym_admin(user):
            config = GymAdminConfig()
        else:
            config = GymUserConfig()

        config.user = user
        config.gym = gym
        config.save()

        return super(GymAddUserView, self).form_valid(form)


class GymUpdateView(WgerFormMixin, LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    """
    View to update an existing gym
    """

    model = Gym
    fields = ('name', 'phone', 'email', 'owner', 'zip_code', 'city', 'street')
    title = gettext_lazy('Edit gym')
    permission_required = 'gym.change_gym'

    def dispatch(self, request, *args, **kwargs):
        """
        Only managers for this gym and general managers can edit the gym
        """
        if not request.user.is_authenticated:
            return HttpResponseForbidden()

        if request.user.has_perm(MANAGE_GYM) and not request.user.has_perm(MANAGE_ALL_GYMS):
            if request.user.userprofile.gym_id != int(self.kwargs['pk']):
                return HttpResponseForbidden()
        return super(GymUpdateView, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """
        Send some additional data to the template
        """
        context = super(GymUpdateView, self).get_context_data(**kwargs)
        context['title'] = _('Edit {0}').format(self.object)
        return context


class GymDeleteView(WgerDeleteMixin, LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    """
    View to delete an existing gym
    """

    model = Gym
    success_url = reverse_lazy('gym:gym:list')
    permission_required = 'gym.delete_gym'

    def get_context_data(self, **kwargs):
        """
        Send some additional data to the template
        """
        context = super(GymDeleteView, self).get_context_data(**kwargs)
        context['title'] = _('Delete {0}?').format(self.object)
        return context
