from django.test import TestCase
from django.urls import reverse
from django.db import IntegrityError
from django.contrib.auth.models import User
from .models import UserProfile, Building, Category, MaintenanceIssue, IssueAssignment, TechnicianSkill


class CampusFixTests(TestCase):
    def setUp(self):
        self.building = Building.objects.create(code='ENG-A', name='Engineering Block A', floors=4)
        self.category = Category.objects.create(name='Electrical', base_cost=800, sla_hours=8)

        self.student = User.objects.create_user(
            username='student1',
            email='student1@example.com',
            password='StrongPassword@123',
        )
        UserProfile.objects.create(user=self.student, role='Student')

        self.staff = User.objects.create_user(
            username='staff1',
            email='staff1@example.com',
            password='StrongPassword@123',
        )
        UserProfile.objects.create(user=self.staff, role='Staff')

        self.issue = MaintenanceIssue.objects.create(
            created_by=self.student,
            building=self.building,
            category=self.category,
            room_number='101',
            urgency=3,
            estimated_cost=2400,
            description='Ceiling fan sparking',
            status='Open',
        )

    def test_create_ticket_auto_assigns_and_computes_priority(self):
        self.client.login(username='student1', password='StrongPassword@123')
        response = self.client.post(reverse('report'), {
            'building': self.building.id,
            'room_number': ' 204 ',
            'category': self.category.id,
            'urgency': 5,
            'description': '  Projector power outlet burned  ',
        })
        self.assertEqual(response.status_code, 302)
        created = MaintenanceIssue.objects.get(room_number='204')
        self.assertEqual(created.priority, 'High')
        self.assertEqual(created.estimated_cost, 4000)
        self.assertTrue(IssueAssignment.objects.filter(issue=created, assigned_to=self.staff).exists())

    def test_duplicate_ticket_blocked_on_create_and_edit(self):
        self.client.login(username='student1', password='StrongPassword@123')
        # Duplicate on create (with extra spaces)
        resp_create = self.client.post(reverse('report'), {
            'building': self.building.id,
            'room_number': ' 101 ',
            'category': self.category.id,
            'urgency': 2,
            'description': 'ceiling fan sparking',
        })
        self.assertEqual(resp_create.status_code, 200)
        self.assertEqual(MaintenanceIssue.objects.count(), 1)

        # Second distinct ticket, then attempt to edit it into a duplicate of ticket 1
        second = MaintenanceIssue.objects.create(
            created_by=self.student,
            building=self.building,
            category=self.category,
            room_number='305',
            urgency=2,
            description='Loose switchboard',
        )
        resp_edit = self.client.post(reverse('edit_issue', args=[second.id]), {
            'building': self.building.id,
            'room_number': '101 ',
            'category': self.category.id,
            'urgency': 3,
            'description': 'Ceiling fan sparking',
        })
        self.assertEqual(resp_edit.status_code, 200)
        second.refresh_from_db()
        self.assertEqual(second.room_number, '305')

    def test_student_can_edit_own_ticket(self):
        self.client.login(username='student1', password='StrongPassword@123')
        response = self.client.post(reverse('edit_issue', args=[self.issue.id]), {
            'building': self.building.id,
            'room_number': '102',
            'category': self.category.id,
            'urgency': 4,
            'description': 'Ceiling fan sparking loudly',
        })
        self.assertEqual(response.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.room_number, '102')
        self.assertEqual(self.issue.priority, 'High')
        self.assertEqual(self.issue.status, 'Open')

    def test_student_cannot_resolve_via_api(self):
        self.client.login(username='student1', password='StrongPassword@123')
        response = self.client.post(reverse('api_resolve_issue', args=[self.issue.id]))
        self.assertEqual(response.status_code, 403)

    def test_staff_can_resolve_via_api(self):
        self.client.login(username='staff1', password='StrongPassword@123')
        response = self.client.post(reverse('api_resolve_issue', args=[self.issue.id]))
        self.assertEqual(response.status_code, 200)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, 'Resolved')

    def test_staff_master_data_crud_and_student_block(self):
        self.client.login(username='student1', password='StrongPassword@123')
        self.assertEqual(self.client.get(reverse('manage_master_data')).status_code, 302)

        self.client.login(username='staff1', password='StrongPassword@123')
        resp = self.client.post(reverse('manage_master_data'), {
            'action': 'add_building',
            'code': 'new-1',
            'name': 'New Academic Wing',
            'floors': 3,
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Building.objects.filter(code='NEW-1').exists())

    def test_urgency_check_constraint(self):
        with self.assertRaises(IntegrityError):
            MaintenanceIssue.objects.create(
                created_by=self.student,
                building=self.building,
                category=self.category,
                room_number='105',
                urgency=9,
                description='Invalid urgency test',
            )

    def test_duplicate_signup_blocked(self):
        response = self.client.post(reverse('signup'), {
            'username': 'student1',
            'email': 'new@example.com',
            'password': 'StrongPassword@123',
            'confirm_password': 'StrongPassword@123',
        })
        self.assertEqual(User.objects.filter(username='student1').count(), 1)
        self.assertEqual(response.status_code, 200)

    def test_non_numeric_filters_and_master_ids_handled_safely(self):
        self.client.login(username='staff1', password='StrongPassword@123')
        self.assertEqual(self.client.get(reverse('issues'), {'category': 'abc'}).status_code, 200)
        self.assertEqual(self.client.post(reverse('manage_master_data'), {'action': 'edit_building', 'building_id': 'abc', 'code': 'X', 'name': 'Y', 'floors': 1}).status_code, 302)

    def test_students_do_not_see_sla_or_cost_estimator(self):
        self.client.login(username='student1', password='StrongPassword@123')
        html = self.client.get(reverse('report')).content.decode()
        self.assertNotIn('est-cost', html)
        self.assertNotIn('est-sla', html)
        self.assertNotIn('SLA', html)
        self.assertNotIn('Base:', html)

    def test_staff_see_sla_and_cost_estimator(self):
        self.client.login(username='staff1', password='StrongPassword@123')
        html = self.client.get(reverse('report')).content.decode()
        self.assertIn('est-cost', html)
        self.assertIn('est-sla', html)

    def test_status_only_edit_keeps_original_cost_snapshot(self):
        self.category.base_cost = 1000
        self.category.save()
        self.client.login(username='staff1', password='StrongPassword@123')
        response = self.client.post(reverse('edit_issue', args=[self.issue.id]), {
            'building': self.building.id,
            'room_number': '101',
            'category': self.category.id,
            'urgency': 3,
            'status': 'In Progress',
            'description': 'Ceiling fan sparking',
        })
        self.assertEqual(response.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, 'In Progress')
        self.assertEqual(self.issue.estimated_cost, 2400)

    def test_login_redirects_to_next_page_and_rejects_external_urls(self):
        creds = {'username': 'student1', 'password': 'StrongPassword@123'}
        response = self.client.post(reverse('login'), {**creds, 'next': reverse('report')})
        self.assertRedirects(response, reverse('report'), fetch_redirect_response=False)
        self.client.logout()
        response = self.client.post(reverse('login'), {**creds, 'next': 'https://evil.example.com/'})
        self.assertRedirects(response, reverse('issues'), fetch_redirect_response=False)

    def test_open_count_ignores_search_and_matches_resolve_api(self):
        MaintenanceIssue.objects.create(
            created_by=self.student, building=self.building, category=self.category,
            room_number='202', urgency=2, estimated_cost=1600,
            description='Loose socket', status='Open',
        )
        self.client.login(username='staff1', password='StrongPassword@123')
        response = self.client.get(reverse('issues'), {'q': 'Loose'})
        self.assertEqual(response.context['open_count'], 2)
        api = self.client.post(reverse('api_resolve_issue', args=[self.issue.id]))
        self.assertEqual(api.json()['open_count'], 1)

    def test_search_by_ticket_code(self):
        self.client.login(username='student1', password='StrongPassword@123')
        response = self.client.get(reverse('issues'), {'q': self.issue.ticket_code()})
        self.assertContains(response, 'Ceiling fan sparking')
        response = self.client.get(reverse('issues'), {'q': 'cf-9999'})
        self.assertNotContains(response, 'Ceiling fan sparking')

    def test_category_change_reroutes_to_skilled_technician(self):
        plumbing = Category.objects.create(name='Plumbing', base_cost=600, sla_hours=12)
        second = User.objects.create_user(
            username='staff2', email='staff2@example.com', password='StrongPassword@123')
        profile2 = UserProfile.objects.create(user=second, role='Staff')
        TechnicianSkill.objects.filter(technician=profile2, category=self.category).delete()
        IssueAssignment.objects.create(issue=self.issue, assigned_to=self.staff)

        self.client.login(username='staff1', password='StrongPassword@123')
        response = self.client.post(reverse('edit_issue', args=[self.issue.id]), {
            'building': self.building.id,
            'room_number': '101',
            'category': plumbing.id,
            'urgency': 3,
            'status': 'Open',
            'description': 'Ceiling fan sparking',
        })
        self.assertEqual(response.status_code, 302)
        self.issue.refresh_from_db()
        self.assertEqual(IssueAssignment.objects.get(issue=self.issue).assigned_to, second)
        self.assertEqual(self.issue.estimated_cost, 1800)

    def test_new_tickets_go_to_least_loaded_skilled_technician(self):
        second = User.objects.create_user(
            username='staff2', email='staff2@example.com', password='StrongPassword@123')
        UserProfile.objects.create(user=second, role='Staff')
        IssueAssignment.objects.create(issue=self.issue, assigned_to=self.staff)

        self.client.login(username='student1', password='StrongPassword@123')
        self.client.post(reverse('report'), {
            'building': self.building.id,
            'room_number': '305',
            'category': self.category.id,
            'urgency': 2,
            'description': 'Socket not working',
        })
        created = MaintenanceIssue.objects.get(room_number='305')
        self.assertEqual(IssueAssignment.objects.get(issue=created).assigned_to, second)

    def test_duplicate_building_name_is_case_insensitive(self):
        self.client.login(username='staff1', password='StrongPassword@123')
        self.client.post(reverse('manage_master_data'), {
            'action': 'add_building', 'code': 'NEW-1', 'name': 'engineering block a', 'floors': 2,
        })
        self.assertFalse(Building.objects.filter(code='NEW-1').exists())

    def test_editing_ticket_with_missing_attachment_file_does_not_crash(self):
        self.issue.attachment = 'issue_attachments/ghost_file_that_does_not_exist.txt'
        self.issue.save()
        self.client.login(username='staff1', password='StrongPassword@123')
        response = self.client.post(reverse('edit_issue', args=[self.issue.id]), {
            'building': self.building.id,
            'room_number': '101',
            'category': self.category.id,
            'urgency': 3,
            'status': 'In Progress',
            'description': 'Ceiling fan sparking',
        })
        self.assertEqual(response.status_code, 302)