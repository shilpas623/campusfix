import os
from django import forms
from django.core.files.uploadedfile import UploadedFile
from .models import MaintenanceIssue, Building, Category


def validate_attachment_file(uploaded_file):
    # Only freshly uploaded files are checked. A file already stored on the ticket is
    # returned untouched (it may even be missing from disk, and must not crash the edit).
    if uploaded_file and isinstance(uploaded_file, UploadedFile):
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.pdf', '.docx', '.txt']
        ext = os.path.splitext(uploaded_file.name)[1].lower()
        if ext not in allowed_extensions:
            raise forms.ValidationError("Invalid file type. Allowed: JPG, PNG, PDF, DOCX, TXT.")
        if uploaded_file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("File size cannot exceed 5 MB.")
    return uploaded_file


def check_duplicate_active_issue(building, room_number, category, description, exclude_id=None):
    if building and room_number and category and description:
        qs = MaintenanceIssue.objects.filter(
            building=building,
            room_number__iexact=room_number.strip(),
            category=category,
            description__iexact=description.strip(),
        ).exclude(status='Resolved')

        if exclude_id is not None:
            qs = qs.exclude(id=exclude_id)

        if qs.exists():
            raise forms.ValidationError(
                "Duplicate Ticket: An active issue with the same building, room, category, and description already exists."
            )


class MaintenanceIssueForm(forms.ModelForm):
    class Meta:
        model = MaintenanceIssue
        fields = [
            'building',
            'room_number',
            'category',
            'urgency',
            'description',
            'attachment',
        ]
        widgets = {
            'building': forms.Select(attrs={'id': 'building'}),
            'room_number': forms.TextInput(attrs={'id': 'location', 'placeholder': 'e.g., 204 or Lab 3'}),
            'category': forms.Select(attrs={'id': 'category'}),
            'urgency': forms.NumberInput(attrs={'id': 'urgency', 'min': 1, 'max': 5}),
            'description': forms.Textarea(attrs={'id': 'description', 'rows': 4, 'placeholder': 'Describe the issue clearly...'}),
            'attachment': forms.ClearableFileInput(attrs={'id': 'attachment', 'accept': '.jpg,.jpeg,.png,.pdf,.docx,.txt'}),
        }

    def clean_room_number(self):
        return (self.cleaned_data.get('room_number') or '').strip()

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()

    def clean_urgency(self):
        urgency = self.cleaned_data.get('urgency')
        if urgency is None or urgency < 1 or urgency > 5:
            raise forms.ValidationError("Urgency must be between 1 and 5.")
        return urgency

    def clean_attachment(self):
        return validate_attachment_file(self.cleaned_data.get('attachment'))

    def clean(self):
        cleaned_data = super().clean()
        check_duplicate_active_issue(
            cleaned_data.get('building'),
            cleaned_data.get('room_number'),
            cleaned_data.get('category'),
            cleaned_data.get('description'),
        )
        return cleaned_data


class MaintenanceIssueEditForm(forms.ModelForm):
    class Meta:
        model = MaintenanceIssue
        fields = [
            'building',
            'room_number',
            'category',
            'urgency',
            'status',
            'description',
            'attachment',
        ]
        widgets = {
            'building': forms.Select(attrs={'id': 'building'}),
            'room_number': forms.TextInput(attrs={'id': 'location'}),
            'category': forms.Select(attrs={'id': 'category'}),
            'urgency': forms.NumberInput(attrs={'id': 'urgency', 'min': 1, 'max': 5}),
            'status': forms.Select(attrs={'id': 'status'}),
            'description': forms.Textarea(attrs={'id': 'description', 'rows': 4}),
            'attachment': forms.ClearableFileInput(attrs={'id': 'attachment', 'accept': '.jpg,.jpeg,.png,.pdf,.docx,.txt'}),
        }

    def clean_room_number(self):
        return (self.cleaned_data.get('room_number') or '').strip()

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()

    def clean_urgency(self):
        urgency = self.cleaned_data.get('urgency')
        if urgency is None or urgency < 1 or urgency > 5:
            raise forms.ValidationError("Urgency must be between 1 and 5.")
        return urgency

    def clean_attachment(self):
        return validate_attachment_file(self.cleaned_data.get('attachment'))

    def clean(self):
        cleaned_data = super().clean()
        check_duplicate_active_issue(
            cleaned_data.get('building'),
            cleaned_data.get('room_number'),
            cleaned_data.get('category'),
            cleaned_data.get('description'),
            exclude_id=self.instance.id,
        )
        return cleaned_data


class BuildingForm(forms.ModelForm):
    class Meta:
        model = Building
        fields = ['code', 'name', 'floors']
        widgets = {
            'code': forms.TextInput(attrs={'placeholder': 'e.g., ENG-B'}),
            'name': forms.TextInput(attrs={'placeholder': 'e.g., Engineering Block B'}),
            'floors': forms.NumberInput(attrs={'min': 1}),
        }

    def clean_code(self):
        return (self.cleaned_data.get('code') or '').strip().upper()

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if Building.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A building with this name already exists.")
        return name


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'base_cost', 'sla_hours']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g., HVAC & Cooling'}),
            'base_cost': forms.NumberInput(attrs={'min': 0, 'step': '50'}),
            'sla_hours': forms.NumberInput(attrs={'min': 1}),
        }

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if Category.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A category with this name already exists.")
        return name