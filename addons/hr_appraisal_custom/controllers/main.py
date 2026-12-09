# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import content_disposition, request


class AppraisalDocumentController(http.Controller):

    @http.route('/hr_appraisal_custom/document/<int:appraisal_id>', type='http', auth='user', methods=['GET'])
    def appraisal_document(self, appraisal_id, **kwargs):
        """Serve the PDF document of a completed interview to a user who can read it."""
        appraisal = request.env['hr.appraisal.custom'].browse(appraisal_id).exists()
        if not appraisal:
            raise request.not_found()
        appraisal.check_access('read')
        if appraisal.state != 'done':
            raise request.not_found()
        content = appraisal._render_document()
        return request.make_response(content, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Length', str(len(content))),
            ('Content-Disposition', content_disposition(appraisal._document_filename())),
            ('Cache-Control', 'no-store'),
        ])
