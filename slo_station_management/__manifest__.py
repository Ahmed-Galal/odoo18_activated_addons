# -*- coding: utf-8 -*-
{
    'name': "Gas Station Management",
    'depends': ['base', 'web', 'mail','fleet'],
    'data': [
        #security
        'security/ir.model.access.csv',
        'security/station_security.xml',

        #data
        'data/sequence.xml',

        #views
        'views/booking.xml',
        'views/station.xml',
        'views/station_lane.xml',
        'views/gas_pump.xml',
        'views/booking_list.xml',
        'views/counter_screen_view.xml',
        'views/menus.xml',


    ],
    'assets': {
            'web.assets_backend': [
                'slo_station_management/static/src/**/*.js',
                'slo_station_management/static/src/**/*.xml',
            ],
        },
    "author": "Saw Lwin Oo",
    "license": "LGPL-3",
    "summary": "Gas Station Management",
}
