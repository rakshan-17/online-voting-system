from django.contrib import admin
from .models import Candidate, Vote, VoterFace


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ('name', 'department', 'votes')
    search_fields = ('name', 'department')


@admin.register(VoterFace)
class VoterFaceAdmin(admin.ModelAdmin):
    list_display = ('user',)


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ('voter', 'candidate')
