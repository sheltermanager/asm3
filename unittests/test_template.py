
import unittest
from unittest.mock import patch
from unittests import base

import base64
import asm3.publishers.html
import asm3.template
import asm3.utils

class TestTemplate(unittest.TestCase):

    def test_get_html_template(self):
        self.assertNotEqual("", asm3.template.get_html_template(base.get_dbo(), "animalview")[0])

    def test_foundanimal_view_template(self):
        dbo = base.get_dbo()
        saved = ("Shelter header", "Found animal", "Shelter footer")
        with patch.object(asm3.template, "get_html_template", return_value=saved) as lookup:
            self.assertEqual(saved, asm3.publishers.html.get_foundanimal_view_template(dbo))
            lookup.assert_called_once_with(dbo, "foundanimalview")

    def test_foundanimal_view_template_fallback(self):
        dbo = base.get_dbo()
        bundled = asm3.template.get_html_template_from_file(dbo, "foundanimalview")
        with patch.object(asm3.template, "get_html_template", return_value=("", "", "")):
            self.assertEqual(bundled, asm3.publishers.html.get_foundanimal_view_template(dbo))

    def test_get_html_templates(self):
        self.assertNotEqual(0, len(asm3.template.get_html_templates(base.get_dbo())))

    def test_get_html_template_names(self):
        self.assertNotEqual(0, len(asm3.template.get_html_template_names(base.get_dbo())))

    def test_update_html_template(self):
        asm3.template.update_html_template(base.get_dbo(), "test", "testtemplate", "head", "body", "foot")
        self.assertNotEqual("", asm3.template.get_html_template(base.get_dbo(), "testtemplate")[0])

    def test_delete_html_template(self):
        asm3.template.update_html_template(base.get_dbo(), "test", "testtemplate", "head", "body", "foot")
        asm3.template.delete_html_template(base.get_dbo(), "test", "testtemplate")
        self.assertEqual("", asm3.template.get_html_template(base.get_dbo(), "testtemplate")[0])

    def test_get_document_templates(self):
        self.assertNotEqual(0, len(asm3.template.get_document_templates(base.get_dbo())))

    def test_get_document_templates_defaults(self):
        self.assertNotEqual(0, len(asm3.template.get_document_templates_defaults(base.get_dbo())))

    def test_get_document_template_content(self):
        nid = asm3.template.create_document_template(base.get_dbo(), "test", asm3.utils.uuid_b64())
        self.assertNotEqual("", asm3.template.get_document_template_content(base.get_dbo(), nid))

    def test_get_document_template_name(self):
        nid = asm3.template.create_document_template(base.get_dbo(), "test", asm3.utils.uuid_b64())
        self.assertNotEqual("", asm3.template.get_document_template_name(base.get_dbo(), nid))

    def test_create_document_template(self):
        nid = asm3.template.create_document_template(base.get_dbo(), "test", asm3.utils.uuid_b64())
        self.assertNotEqual(nid, 0)

    def test_clone_document_template(self):
        nid = asm3.template.clone_document_template(base.get_dbo(), "test", 1, asm3.utils.uuid_b64())
        self.assertNotEqual(nid, 0)

    def test_delete_document_template(self):
        nid = asm3.template.create_document_template(base.get_dbo(), "test", asm3.utils.uuid_b64())
        asm3.template.delete_document_template(base.get_dbo(), "test", nid)
        self.assertEqual("", asm3.template.get_document_template_name(base.get_dbo(), nid))

    def test_rename_document_template(self):
        firstname = asm3.utils.uuid_b64()
        secondname = asm3.utils.uuid_b64()
        nid = asm3.template.create_document_template(base.get_dbo(), "test", firstname)
        asm3.template.rename_document_template(base.get_dbo(), "test", nid, secondname)
        self.assertTrue(asm3.template.get_document_template_name(base.get_dbo(), nid).endswith(secondname + ".html"))

    def test_update_document_template_content(self):
        nid = asm3.template.create_document_template(base.get_dbo(), "test", asm3.utils.uuid_b64())
        asm3.template.update_document_template_content(base.get_dbo(), "test", nid, b"<xx>")
        rv = asm3.template.get_document_template_content(base.get_dbo(), nid)
        self.assertEqual(rv, b"<xx>")


