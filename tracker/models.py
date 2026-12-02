import os
from decimal import Decimal
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User


# TABLE 1: UserProfile (1:1 with User, M:N with Category via TechnicianSkill)
class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('Student', 'Student / Faculty'),
        ('Staff', 'Maintenance Staff'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='Student', db_default='Student')
    phone = models.CharField(max_length=15, blank=True, default='', db_default='')
    skills = models.ManyToManyField('Category', through='TechnicianSkill', related_name='specialists')

    def __str__(self):
        return f"{self.user.username} ({self.role})"


# TABLE 2: Building (1:N with MaintenanceIssue)
class Building(models.Model):
    code = models.CharField(max_length=15, unique=True)
    name = models.CharField(max_length=100, unique=True)
    floors = models.PositiveIntegerField(default=3, db_default=3)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(floors__gte=1), name='building_floors_gte_1')
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


# TABLE 3: Category (1:N with MaintenanceIssue, M:N with UserProfile)
class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)
    base_cost = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('500.00'), db_default=Decimal('500.00'))
    sla_hours = models.PositiveIntegerField(default=24, db_default=24)

    class Meta:
        verbose_name_plural = "Categories"
        constraints = [
            models.CheckConstraint(condition=Q(base_cost__gte=0), name='category_base_cost_gte_0'),
            models.CheckConstraint(condition=Q(sla_hours__gte=1), name='category_sla_hours_gte_1'),
        ]

    def __str__(self):
        return self.name


# TABLE 4: TechnicianSkill (Junction Table for M:N: UserProfile <-> Category)
class TechnicianSkill(models.Model):
    CERTIFICATION_CHOICES = [
        ('Basic', 'Basic'),
        ('Certified', 'Certified'),
        ('Lead', 'Lead Specialist'),
    ]

    technician = models.ForeignKey(UserProfile, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    certification_level = models.CharField(
        max_length=20,
        choices=CERTIFICATION_CHOICES,
        default='Certified',
        db_default='Certified',
    )
    assigned_since = models.DateField(auto_now_add=True)

    class Meta:
        unique_together = ('technician', 'category')

    def __str__(self):
        return f"{self.technician.user.username} -> {self.category.name} ({self.certification_level})"


# TABLE 5: MaintenanceIssue (Strict 3NF: reporter info via created_by FK, priority derived from urgency)
class MaintenanceIssue(models.Model):
    STATUS_CHOICES = [
        ('Open', 'Open'),
        ('In Progress', 'In Progress'),
        ('Resolved', 'Resolved'),
    ]

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='issues')
    building = models.ForeignKey(Building, on_delete=models.PROTECT, related_name='issues')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='issues')
    room_number = models.CharField(max_length=50)
    urgency = models.IntegerField(default=2, db_default=2)
    # Historical cost snapshot at time of creation (category.base_cost * urgency)
    estimated_cost = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('1000.00'),
        db_default=Decimal('1000.00'),
    )
    description = models.TextField()
    attachment = models.FileField(upload_to='issue_attachments/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Open', db_default='Open')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(urgency__gte=1) & Q(urgency__lte=5),
                name='issue_urgency_between_1_and_5',
            ),
            models.CheckConstraint(
                condition=Q(estimated_cost__gte=0),
                name='issue_estimated_cost_gte_0',
            ),
        ]

    @property
    def priority(self):
        if self.urgency >= 4:
            return 'High'
        if self.urgency <= 2:
            return 'Low'
        return 'Medium'

    def ticket_code(self):
        return f"#CF-{100 + self.id}"

    def location_display(self):
        return f"{self.building.code}, Room {self.room_number}"

    def filename(self):
        if self.attachment:
            return os.path.basename(self.attachment.name)
        return ""

    def __str__(self):
        return f"{self.ticket_code()} - {self.location_display()} ({self.status})"


# TABLE 6: IssueAssignment (1:1 Assignment of Staff to an Issue)
class IssueAssignment(models.Model):
    issue = models.OneToOneField(MaintenanceIssue, on_delete=models.CASCADE, related_name='assignment')
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assigned_tickets')
    assigned_at = models.DateTimeField(auto_now_add=True)
    remarks = models.CharField(max_length=200, default='Assigned for inspection', db_default='Assigned for inspection')

    def __str__(self):
        return f"{self.issue.ticket_code()} assigned to {self.assigned_to.username}"


# TABLE 7: MaintenanceLog (Audit Trail: 1:N with MaintenanceIssue)
class MaintenanceLog(models.Model):
    issue = models.ForeignKey(MaintenanceIssue, on_delete=models.CASCADE, related_name='logs')
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action_note = models.CharField(max_length=255)
    logged_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.issue.ticket_code()}] {self.action_note}"


@receiver(post_save, sender=UserProfile)
def assign_default_staff_skills(sender, instance, **kwargs):
    if instance.role == 'Staff':
        for cat in Category.objects.order_by('id')[:2]:
            TechnicianSkill.objects.get_or_create(
                technician=instance,
                category=cat,
                defaults={'certification_level': 'Certified'},
            )