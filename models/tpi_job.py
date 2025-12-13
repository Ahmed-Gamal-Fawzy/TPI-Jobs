from odoo import models, fields, api
from odoo.tools import format_date

class TpiJob(models.Model):
    _name = 'tpi.job'
    _description = "TPI_JOB"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Job ID", required=True, readonly=True, default='New')
    client_id = fields.Many2one('res.partner', string="Client")
    location = fields.Char(string="Location")
    inspection_date = fields.Date(string="Scheduled date")
    status = fields.Selection([
        ('new', 'New'),
        ('assigned', 'Assigned'),
        ('completed', 'Completed'),
        ('overdue', 'Overdue')
    ], string="Status", default='new')
    inspector_id = fields.Many2one('hr.employee', string="Assigned Inspector")
    remarks = fields.Text(string="Notes")
    po_number = fields.Char(string="Client PO Number")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('tpi.job.sequence') or 'New'
        return super().create(vals_list)

    def action_assign(self):
        self.ensure_one()
        if self.status == 'assigned':
            return True
        self.write({'status': 'assigned'})
        today = fields.Date.today()
        inspector_name = self.inspector_id.name or 'Unknown Inspector'
        remarks_text = f"Job assigned on {format_date(self.env, today)} to {inspector_name}."
        if self.remarks:
            self.remarks = f"{self.remarks}\n\n{remarks_text}"
        else:
            self.remarks = remarks_text
        if self.inspector_id.work_email:
            template = self.env.ref('tpi_job_management_test.email_template_job_assigned', raise_if_not_found=False)
            if template:
                try:
                    template.with_context(assigner_name=self.env.user.name).send_mail(
                        self.id,
                        force_send=True,
                        raise_delivery_errors=False
                    )
                except Exception as e:
                    _logger = self.env['ir.logging']
                    _logger.create({
                        'name': 'Job Assignment Email Failed',
                        'type': 'server',
                        'message': str(e),
                        'path': 'tpi_job_management_test',
                        'func': 'action_assign',
                        'line': '1'
                    })
        self.message_post(
            body=f"""
                <p><strong>Job Assigned</strong></p>
                <ul>
                    <li>Assigned to: <strong>{inspector_name}</strong></li>
                    <li>Date: {format_date(self.env, today)}</li>
                    <li>Assigner: {self.env.user.name}</li>
                </ul>
            """,
            subject=f"Job {self.name} Assigned",
            message_type='notification',
            subtype_xmlid='mail.mt_comment'
        )

        return True
    def action_complete(self):
        self.write({'status': 'completed'})

    def action_mark_overdue(self):
        overdue_jobs = self.search([
            ('inspection_date', '<', fields.Date.today()),
            ('status', '!=', 'completed'),
            ('status', '!=', 'overdue')
        ])
        if overdue_jobs:
            overdue_jobs.write({'status': 'overdue'})
            admin_users = self.env['res.users'].search([('share', '=', False)])
            for job in overdue_jobs:
                message_body = f"""
                Job {job.name} is overdue.
                Client: {job.client_id.name or 'Not specified'}
                Location: {job.location or 'Not specified'}
                Scheduled Date: {job.inspection_date}
                """
                for admin in admin_users:
                    job.message_post(
                        body=message_body,
                        partner_ids=[admin.partner_id.id],
                        message_type='email',
                        subtype_xmlid='mail.mt_comment',
                    )

    def action_print_report(self):
        return self.env.ref('tpi_job_management_test.action_tpi_report').report_action(self)


