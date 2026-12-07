import factory
from django.contrib.auth.models import Group

from apps.accounts.models import User
from apps.accounts.services import DIRECTOR_GROUP, PERSONAL_GROUP

ROLE_GROUPS = {"director": DIRECTOR_GROUP, "personal": PERSONAL_GROUP}


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"staff{n}@example.test")
    username = factory.SelfAttribute("email")
    display_name = factory.Sequence(lambda n: f"Personal de prueba {n}")
    password = factory.django.Password("test-password")

    class Params:
        director = factory.Trait(role_groups__director=True)
        personal = factory.Trait(role_groups__personal=True)

    @factory.post_generation
    def role_groups(self, create, extracted, **roles):
        if not create:
            return
        for role, wanted in roles.items():
            if wanted:
                group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
                self.groups.add(group)
