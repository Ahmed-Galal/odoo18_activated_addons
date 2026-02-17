/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, useState, onWillStart, useRef} from "@odoo/owl";


export class CounterScreen extends Component {

    setup(){
        this.states = useState({
            currentCounter: null, currentBooking: null, missingBooking: [], waitingBooking: [], finishBooking: [],
        });
        this.orm = this.env.services.orm
        this.route = this.env.services.router;
        this.dialog = this.env.services.dialog;
        this.busService = this.env.services.bus_service
    }



}
CounterScreen.template = "slo_station_management.counter_screen";

registry.category("actions").add("slo_station_management.counter_screen_action", CounterScreen);