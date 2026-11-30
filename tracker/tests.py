from django.test import TestCase
from django.urls import reverse
from django.db import IntegrityError
from django.contrib.auth.models import User
from .models import UserProfile, Building, Category, MaintenanceIssue, IssueAssignment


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
