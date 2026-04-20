from django.db import models
from django.contrib.auth.models import User


class Candidate(models.Model):
    name = models.CharField(max_length=100)
    department = models.CharField(max_length=100, default='General')
    photo = models.ImageField(upload_to='candidates/', blank=True, null=True)
    votes = models.IntegerField(default=0)

    def __str__(self):
        return self.name


class VoterFace(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    face_image = models.ImageField(upload_to='faces/')

    def __str__(self):
        return self.user.username


class Vote(models.Model):
    voter = models.OneToOneField(User, on_delete=models.CASCADE)
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.voter.username} -> {self.candidate.name}"
