from odoo import api, fields, models, _ , exceptions


class StationBooking(models.Model):
    _name = 'station.booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Station_Booking'

    name = fields.Char(default=lambda self: _("New"))
    customer = fields.Many2one('res.partner', string="Customer")
    car_id = fields.Many2one("fleet.vehicle", string="Car", tracking=True, )
    station_id = fields.Many2one("station.management", string="Station", tracking=True)
    lane_id = fields.Many2one('station.management.lane')
    pump_ids = fields.Many2many('station.gas.pump', 'station_id')
    booking_date = fields.Datetime(default=lambda self: fields.Datetime.today(), tracking=True)
    unit = fields.Float(required=True)
    currency_id = fields.Many2one('res.currency', related='station_id.currency_id')
    price = fields.Monetary(related='station_id.price_per_unit')
    total = fields.Monetary(compute="_compute_total")
    note = fields.Html()
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('paid', 'Paid'),
        ('accept', 'Accepted'),
        ('reschedule', 'Reschedule'),
        ('arrived', 'Arrived'),
        ('done', 'Done'),
        ('cancel', 'Canceled'),

    ], default='draft', tracking=True)

    @api.model
    def create(self, values):
        if values.get('name', _('New')) == _('New'):
            values['name'] = self.env['ir.sequence'].next_by_code('station.booking') or _('New')
        return super(StationBooking, self).create(values)

    @api.depends('unit')
    def _compute_total(self):
        for booking in self:
            booking.total = booking.price * booking.unit

    def action_confirm(self):
        self.env['bus.bus']._sendone('gas_station_management', 'station.booking/confirm', self.read()[0])
        self.change_state('confirm')

    def action_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_cancel(self):
        for rec in self:
            rec.state = 'cancel'

    def action_paid(self):
        self.env['bus.bus']._sendone('gas_station_management', 'station.booking/paid', self.read()[0])
        self.change_state('paid')


    def action_accepted(self):
        self.change_state('accept')

    def action_complete(self):
        self.change_state('done')

    def action_reschedule(self):
        self.change_state('reschedule')

    def action_arrived(self):
        self.env['bus.bus']._sendone('gas_station_management', 'station.booking/arrive', self.read()[0])
        self.change_state('arrived')

    def change_state(self, new_state):
        for rec in self:
            if rec.is_allowed_transition(rec.state, new_state):
                rec.state = new_state

            else:
                msg = _('Moving from %s to %s is not allowed') % (rec.state, new_state)
                raise exceptions.UserError(msg)

    @api.model
    def is_allowed_transition(self, old_state, new_state):
        allowed = [('draft', 'confirm'),
                   ('confirm', 'paid'),
                   ('paid', 'accept'),
                   ('accept', 'reschedule'),
                   ('accept', 'arrived'),
                   ('reschedule', 'arrived'),
                   ('arrived', 'done'),
                   ]
        return (old_state, new_state) in allowed
