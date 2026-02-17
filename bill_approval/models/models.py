# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Override the state field to include approval states
    state = fields.Selection(selection_add=[
        ('waiting_approval', 'Waiting for Approval'),
        ('rejected', 'Rejected'),
    ], ondelete={'waiting_approval': 'set default', 'rejected': 'set default'})  # Define ondelete policy
    approval_date = fields.Date(string="Approval Date", readonly=True, copy=False)

    # Optionally define default value for approval state
    _defaults = {
        'approval_state': 'draft',  # Set default value if needed
    }

    def action_submit_for_approval(self):
        self.ensure_one()
        # Ensure it's a vendor bill (purchase bill) and in draft state
        if self.move_type != 'in_invoice':
            raise UserError("Approval workflow is only for purchase bills.")
        if self.state != 'draft':
            raise UserError("Only draft bills can be submitted for approval.")
        self.state = 'waiting_approval'  # Change state to waiting for approval

    def action_approve_bill(self):
        self.ensure_one()
        # Ensure it's a vendor bill and is waiting for approval
        if self.move_type != 'in_invoice':
            raise UserError("Approval workflow is only for purchase bills.")
        if self.state != 'waiting_approval':
            raise UserError("Only bills waiting for approval can be approved.")
        self.state = 'posted'  # Change state to approved
        self.approval_date = fields.Date.context_today(self)  # Set approval date

    def action_reject_bill(self):
        self.ensure_one()
        # Ensure it's a vendor bill and is waiting for approval
        if self.move_type != 'in_invoice':
            raise UserError("Approval workflow is only for purchase bills.")
        if self.state != 'waiting_approval':
            raise UserError("Only bills waiting for approval can be rejected.")
        self.state = 'rejected'  # Change state back to draft

    @api.depends('restrict_mode_hash_table', 'state')
    def _compute_show_reset_to_draft_button(self):
        for move in self:
            move.show_reset_to_draft_button = (
                    not move.restrict_mode_hash_table \
                    and (move.state == 'cancel'
                         or move.state == 'rejected'  # Add rejected state here
                         or (move.state == 'posted' and not move.need_cancel_request))
            )

    def button_draft(self):
        # Check if any of the moves are not in a state that can be reset to draft
        if any(move.state not in ('cancel', 'posted', 'rejected','waiting_approval') for move in self):
            raise UserError(_("Only posted, cancelled,waiting_approval, or rejected journal entries can be reset to draft."))

        # Check if any of the moves require a cancellation request
        if any(move.need_cancel_request for move in self):
            raise UserError(
                _("You can't reset to draft those journal entries. You need to request a cancellation instead."))

        # Additional check to ensure the move can be set to draft
        self._check_draftable()

        # Remove all analytics entries for this journal
        self.mapped('line_ids.analytic_line_ids').unlink()

        # Remove any reconciliations on the move lines
        self.mapped('line_ids').remove_move_reconcile()

        # Write the new state to draft and reset the is_move_sent flag
        self.write({'state': 'draft', 'is_move_sent': False})
    def _check_draftable(self):
        exchange_move_ids = set()
        if self:
            self.env['account.full.reconcile'].flush_model(['exchange_move_id'])
            self.env['account.partial.reconcile'].flush_model(['exchange_move_id'])
            self._cr.execute(
                """
                    SELECT DISTINCT sub.exchange_move_id
                    FROM (
                        SELECT exchange_move_id
                        FROM account_full_reconcile
                        WHERE exchange_move_id IN %s

                        UNION ALL

                        SELECT exchange_move_id
                        FROM account_partial_reconcile
                        WHERE exchange_move_id IN %s
                    ) AS sub
                """,
                [tuple(self.ids), tuple(self.ids)],
            )
            exchange_move_ids = set([row[0] for row in self._cr.fetchall()])

        for move in self:
            if move.id in exchange_move_ids:
                raise UserError(_('You cannot reset to draft an exchange difference journal entry.'))
            if move.tax_cash_basis_rec_id or move.tax_cash_basis_origin_move_id:
                # If the reconciliation was undone, move.tax_cash_basis_rec_id will be empty;
                # but we still don't want to allow setting the caba entry to draft
                # (it'll have been reversed automatically, so no manual intervention is required),
                # so we also check tax_cash_basis_origin_move_id, which stays unchanged
                # (we need both, as tax_cash_basis_origin_move_id did not exist in older versions).
                raise UserError(_('You cannot reset to draft a tax cash basis journal entry.'))
            if move.restrict_mode_hash_table and move.state == 'posted':
                raise UserError(_('You cannot modify a posted entry of this journal because it is in strict mode.'))