/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, onWillStart, useState, useRef, useEnv, onWillDestroy} from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";
import {ConfirmationDialog} from "@web/core/confirmation_dialog/confirmation_dialog";
import {_t} from "@web/core/l10n/translation";


class BookingList extends Component {

//    setup() {
//        this.dialog = useService("dialog")
//        this.model = "station.booking"
//        this.fields = ['name', "customer", 'car_id', 'station_id', 'booking_date', 'state'];
//        this.orm = useService("orm");
//        this.searchInput = useRef('search-input')
//        this.state = useState({
//            BookingList: [],
//            isChecked: false,
//        })
//
//
//        this.busService = this.env.services.bus_service;
//        this.busChannel = "gas_station_management";
//        this.busService.addChannel(this.busChannel)
//        this.subscribeAllChannel()
//
////        let handleBus = async ({detail: notifications}) => {
////
////            for (const {payload, type} of notifications) {
////                console.log("payload..", payload)
////                let methods = ["station.booking/write", "station.booking/unlink"]
////                this.state.BookingList.map((booking) => {
////                    if (payload.resId === booking.id){
////                        this.notificationService.add(_t("Booking %s is %s .", payload.name, payload.state ), { type: 'success' }, 5000);
////                    }
////                });
////                await this.getAllBooking;
////
////            }
////        };
//
//
//        onWillStart(async () => {
//            await this.getAllBooking()
//            // this.busService.addEventListener('notification', handleBus);
//            // this.busService.addChannel(this.busChannelName);
//        });
//
//        onWillDestroy(() => {
//            // this.busService.removeEventListener('notification', handleBus);
//            // this.busService.deleteChannel(this.busChannelName);
//        })
//
//    }
//    subscribeAllChannel(){
//        this.subscribeBusChannel();
//    }
//    subscribeBusChannel(){
//        this.busService.subscribe('station.booking/arrive',(data)=>{
//            this.state.BookingList.push(data)
//        });
//    }
//
//    // async getAllBooking() {
//    //     this.state.BookingList = await this.orm.searchRead(this.model, [['state', '=', 'arrived']], this.fields);
//    //     console.log(this.state.BookingList)
//    //
//    // }
//
//    async searchBooking() {
//
//        // get input text
//        var text = this.searchInput.el.value
//        // search in the model
//        this.state.BookingList = await this.orm.searchRead(this.model, [['name', 'ilike', text]], this.fields);
//    }
//
//
//    async onDeleteBooking(booking) {
//        console.log(this.dialog)
//        await this.dialog.add(ConfirmationDialog, {
//            body: _t("Are you sure you want to Delete?"),
//            confirmLabel: "Delete",
//            confirm: () => {
//                this.deleteBooking(booking)
//            },
//            cancel: () => {
//            },
//        })
//
//    }
//
//    async deleteBooking(booking) {
//        await this.orm.unlink(this.model, [booking.id])
//        await this.getAllBooking()
//
//    }
//
//
//    toggleCheckbox(e, booking) {
//        this.state.isChecked = e.target.checked;
//
//    }


    // doSomething() {
    //
    //     // Access the checkbox state
    //     const isChecked = this.state.isChecked;
    //
    //     if (isChecked) {
    //
    //         this.deleteBooking()
    //
    //     }
    // }

}

function useStore() {
    const env = useEnv();
    return useState(env.store);
}

BookingList.template = "slo_station_management.booking_list";

registry.category("actions").add("slo_station_management.booking_client_action", BookingList);