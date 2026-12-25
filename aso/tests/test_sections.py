"""The bar's Keywords, Store and Rivals (/go/<section>/) in the free edition: each opens its
own free page, never a Pro address the free edition does not have (aso/sections.py)."""

from unittest import mock

from django.apps import apps as django_apps
from django.test import TestCase
from django.urls import reverse

from aso import sections


class FreeEditionSectionsTest(TestCase):
    def test_every_section_opens_its_free_page(self):
        installed = django_apps.is_installed

        def free(name):
            return False if name == "aso_pro" else installed(name)

        with mock.patch.object(django_apps, "is_installed", side_effect=free):
            for key, page in sections.FREE.items():
                response = self.client.get(reverse("aso:section", args=[key]))
                self.assertEqual(response.status_code, 302, key)
                self.assertEqual(response["Location"], reverse(page), key)
                self.assertEqual(self.client.get(response["Location"]).status_code, 200, key)

    def test_an_unknown_section_is_not_found(self):
        self.assertEqual(self.client.get(reverse("aso:section", args=["nothing"])).status_code, 404)
