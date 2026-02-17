from odoo import models, fields
from odoo import api


class ResPartner(models.Model):
    _inherit = 'res.partner'

    referrer_id = fields.Many2one('res.partner', string="Referred By", help="The referrer who referred this customer.",
                                  readonly=True)
    referees_ids = fields.One2many('res.partner', 'referrer_id', string="Referees",
                                   help="The customers referred by this referrer.")


class LoyaltyProgram(models.Model):
    _inherit = 'loyalty.program'

    program_type = fields.Selection(selection_add=[
        ('referral', 'Referral Program')], ondelete={'referral': 'set default'})
    uses_wallet = fields.Boolean(string="Uses Wallet", default=False,
                                 help="Indicates if this loyalty program uses a wallet.")
    apply_on_first_order_only = fields.Boolean(string="First Order Program", default=False)
    is_new_customer = fields.Boolean(string="New Customers", default=False)
    next_order = fields.Boolean(string="Next Order", default=False)
    can_use_in_dropship = fields.Boolean(string="can_use_in_dropship", default=False)

    @api.onchange('is_new_customer')
    def _onchange_is_new_customer(self):
        if self.is_new_customer:
            self.applies_on = 'future'
        else:
            self.applies_on = 'current'

    def _program_items_name(self):
        res = super(LoyaltyProgram, self)._program_items_name()
        # Adding support for 'referral' program type
        res.update({
            'referral': 'Referral Program'
        })
        return res


class LoyaltyCardInherit(models.Model):
    _inherit = 'loyalty.card'

    referee_partner_ids = fields.Many2many(
        'res.partner',
        string="Referees",
        help="Partners referred by the referrer.", readonly=True)
    program_type = fields.Selection(related='program_id.program_type', store=True)
    # is_referee_used = fields.Boolean(string="Referee Used", default=False,
    #                                  help="True if at least one referee used the coupon.")
    # New fields for wallet and active wallet
    wallet_referrer = fields.Float(
        string="Wallet Referrer",
        tracking=True,
        help="Total points earned by the referrer based on referees."
        , readonly=True)
    active_wallet_referrer = fields.Float(
        string="Active Wallet Referrer",
        tracking=True,
        help="Points that are active and can be used by the referrer."
        , readonly=True)
    is_used = fields.Boolean(default=False)
    coupon_referral_code = fields.Char(string="Added By coupon", readonly=True)


class LoyaltyCardRefereeRel(models.Model):
    _name = 'loyalty_card_res_partner_rel'
    _description = 'Loyalty Card Referee Relation'

    # Define the composite primary key fields if needed
    loyalty_card_id = fields.Many2one('loyalty.card', string='Loyalty Card', required=True, ondelete='cascade',
                                      index=True)
    res_partner_id = fields.Many2one('res.partner', string='Partner', required=True, ondelete='cascade', index=True)

    added_to_wallet = fields.Boolean(string="Added to Wallet", default=False)

    _sql_constraints = [
        ('unique_loyalty_card_partner', 'unique (loyalty_card_id, res_partner_id)',
         'A partner can only be referred by the same loyalty card once!')
    ]
