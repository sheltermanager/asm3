/*global $, jQuery, _, asm, common, config, controller, dlgfx, edit_header, format, header, html, log, tableform, validate */

$(function() {

    "use strict";

    const donations = {

        // Used to let person_loaded know whether we are creating or not
        create_semaphore: false,

        lastanimal: null,
        lastperson: null,
        dialog_row: null,

        model: function() {

            const dialog = {
                add_title: _("Add payment"),
                edit_title: _("Edit payment"),
                edit_perm: 'ocod',  
                close_on_ok: false,
                hide_read_only: true,
                columns: 2,
                fields: [
                    { json_field: "DONATIONTYPEID", post_field: "type", label: _("Type"), type: "select", options: { displayfield: "DONATIONNAME", valuefield: "ID", rows: controller.donationtypes }},
                    { json_field: "DONATIONPAYMENTID", post_field: "payment", label: _("Method"), type: "select", options: { displayfield: "PAYMENTNAME", valuefield: "ID", rows: controller.paymentmethods }},
                    { json_field: "FUNDEDBYOWNERDONATIONID", post_field: "funding", label: _("Fund"), type: "select", options: { displayfield: "FUNDNAME", valuefield: "ID",
                        rows: controller.fundablepayments, prepend: '<option value="0"></option>' },
                        callout: _("Mark this payment as funded by a specific donation"),
                        hideif: function() { return !config.bool("FundedPaymentsEnabled"); }
                    },
                    { json_field: "FREQUENCY", post_field: "frequency", label: _("Frequency"), type: "select", options: { displayfield: "FREQUENCY", valuefield: "ID", rows: controller.frequencies }},
                    { json_field: "DATEDUE", post_field: "due", label: _("Due"), type: "date" },
                    { json_field: "DATE", post_field: "received", label: _("Received"), type: "date" },
                    { json_field: "QUANTITY", post_field: "quantity", label: _("Quantity"), type: "number", 
                        hideif: function() { return !config.bool("DonationQuantities"); } },
                    { json_field: "UNITPRICE", post_field: "unitprice", label: _("Unit Price"), type: "currency", 
                        hideif: function() { return !config.bool("DonationQuantities"); } },
                    { json_field: "DONATION", post_field: "amount", label: _("Amount"), type: "currency", validation: "notblank", 
                        callout: _("This is the gross payment amount, inclusive of any fees and taxes") },
                    { json_field: "FEE", post_field: "fee", label: _("Fee"), type: "currency", 
                        hideif: function() { return !config.bool("DonationFees"); }, 
                        callout: _("If you were charged a transaction fee for receiving this payment, the amount") },
                    { json_field: "", post_field: "destaccount", label: _("Deposit Account"), 
                        hideif: function() { return !config.bool("DonationTrxOverride"); }, 
                        defaultval: config.integer("DonationTargetAccount"),
                        type: "select", options: { displayfield: "CODE", valuefield: "ID", rows: controller.accounts }},
                    { json_field: "CHEQUENUMBER", post_field: "chequenumber", label: _("Check No"), type: "text" },
                    { json_field: "RECEIPTNUMBER", post_field: "receiptnumber", label: _("Receipt No"), type: "text" },
                    { json_field: "ISGIFTAID", post_field: "giftaid", label: _("Gift Aid"), type: "check" },
                    { json_field: "ISVAT", post_field: "vat", label: _("Sales Tax"), type: "check", 
                        hideif: function() { return !config.bool("VATEnabled"); } },
                    { post_field: "vatratechoice", label: _("Tax Rate"), type: "select", options: { displayfield: "TAXRATENAME", valuefield: "ID", rows: controller.taxrates }, 
                        defaultval: config.str("AFDefaultTaxRate"), hideif: function() { return !config.bool("VATEnabled"); } },
                    { json_field: "VATRATE", post_field: "vatrate", label: _("Tax Rate %"), type: "number", 
                    defaultval: 0, hideif: function() { return !config.bool("VATEnabled"); } },
                    { json_field: "VATAMOUNT", post_field: "vatamount", label: _("Tax Amount"), type: "currency",
                        hideif: function() { return !config.bool("VATEnabled"); } },
                    { type: "nextcol" },
                    { json_field: "ANIMALID", post_field: "animal", label: _("Animal"), type: "animal" },
                    { json_field: "OWNERID", post_field: "person", label: _("Person"), type: "person", validation: "notzero" },
                    { json_field: "MOVEMENTID", post_field: "movement", label: _("Movement"), type: "select", options: "" },
                    { json_field: "COMMENTS", post_field: "comments", label: _("Comments"), type: "textarea" },
                    { json_field: "ISFUNDINGSOURCE", post_field: "isfundingsource", label: _("Funding Source"), type: "check",
                        callout: _("This payment can be used as a source of funds for other payments"),
                        hideif: function() { return !config.bool("FundedPaymentsEnabled"); }
                    }
                ]
            };

            const table = {
                rows: controller.rows,
                idcolumn: "ID",
                edit: function(row) {
                    tableform.dialog_show_edit(dialog, row, {
                        onvalidate: function() {
                            return donations.validation();
                        },
                        onchange: function() {
                            tableform.fields_update_row(dialog.fields, row);
                            donations.set_extra_fields(row);
                            tableform.fields_post(dialog.fields, "mode=update&donationid=" + row.ID, "donation")
                                .then(function(response) {
                                    donations.calculate_total();
                                    tableform.table_update(table);
                                    tableform.dialog_close();
                                })
                                .fail(function() {
                                    tableform.dialog_enable_buttons();
                                });
                        },
                        onload: function() {
                            tableform.fields_populate_from_json(dialog.fields, row);
                            donations.dialog_row = row;
                            donations.create_semaphore = false;
                            donations.update_movements(row.OWNERID);
                            // Only allow destination account to be overridden when the received date
                            // hasn't been set yet.
                            $("#destaccountrow").toggle( config.bool("DonationTrxOverride") && !row.DATE );
                            $("#destaccount").select("value", config.integer("DonationTargetAccount"));
                            $("#receiptnumberrow").show();
                            $("#receiptnumber").prop("disabled", true);
                            $("#vatratechoicerow").hide();
                            if (row.ISVAT == 1) {
                                $("#vatraterow").show();
                                $("#vatamountrow").show();
                            }
                            else {
                                $("#vatraterow").hide();
                                $("#vatamountrow").hide();
                            }
                            $("#isfundingsource").change();
                            $("#funding").change();
                        }
                    });
                },
                overdue: function(row) {
                    return !row.DATE && format.date_js(row.DATEDUE) < common.today_no_time();
                },
                columns: [
                    { field: "DONATIONNAME", display: _("Type"),
                        formatter: function(row) {
                            if (row.FUNDEDBYOWNERDONATIONID && row.FUNDEDBYOWNERDONATIONID != 0) {
                                return tableform.table_render_edit_link(row.ID, row.DONATIONNAME, " " + html.icon("donation", _("This payment was funded")));
                            } else {
                                return tableform.table_render_edit_link(row.ID, row.DONATIONNAME);
                            }
                        }
                    },
                    { field: "PAYMENTNAME", display: _("Method") },
                    { field: "FREQUENCYNAME", display: _("Frequency") },
                    { field: "DATEDUE", display: _("Due"), formatter: tableform.format_date },
                    { field: "DATE", display: _("Received"), formatter: tableform.format_date, initialsort: true, initialsortdirection: "desc" },
                    { field: "RECEIPTNUMBER", display: _("Receipt No") },
                    { field: "QUANTITY", display: _("Qty"), hideif: function() { return !config.bool("DonationQuantities"); } },
                    { field: "DONATION", display: _("Amount"), formatter: tableform.format_currency },
                    { field: "FEE", display: _("Fee"), formatter: tableform.format_currency, hideif: function() { return !config.bool("DonationFees"); }},
                    { field: "VATAMOUNT", display: _("Tax"), formatter: tableform.format_currency, hideif: function() { return !config.bool("VATEnabled"); } },
                    { field: "PERSON", display: _("Person"),
                        formatter: function(row) {
                            if (row.OWNERID) {
                                return html.person_link(row.OWNERID, row.OWNERNAME);
                            }
                            return "";
                        },
                        hideif: function(row) {
                            return controller.name.indexOf("person_") != -1;
                        }
                    },
                    { field: "ANIMAL", display: _("Animal"), 
                        formatter: function(row) {
                            if (!row.ANIMALID || row.ANIMALID == 0) { return ""; }
                            let s = html.animal_link(row);
                            return s;
                        },
                        hideif: function(row) {
                            return controller.name.indexOf("animal_") != -1;
                        }
                    },
                    { field: "COMMENTS", display: _("Comments"), formatter: tableform.format_comments }
                ]
            };

            const buttons = [
                { id: "new", text: _("New Payment"), icon: "new", enabled: "always", perm: "oaod",
                    click: function() { 
                        tableform.dialog_show_add(dialog, {
                            onvalidate: function() {
                                return donations.validation();
                            },
                            onadd: async function() {
                                try {
                                    let response = await tableform.fields_post(dialog.fields, "mode=create", "donation");
                                    let row = {};
                                    row.ID = response.split("|")[0];
                                    tableform.fields_update_row(dialog.fields, row);
                                    donations.set_extra_fields(row);
                                    row.RECEIPTNUMBER = response.split("|")[1];
                                    controller.rows.push(row);
                                    tableform.table_update(table);
                                    donations.calculate_total();
                                    tableform.dialog_close();
                                }
                                catch(err) {
                                    tableform.dialog_enable_buttons();   
                                }
                            },
                            onload: function() {
                                donations.create_semaphore = true;
                                // Editing can hide the destination account field - show it if the option is on
                                $("#destaccountrow").toggle(config.bool("DonationTrxOverride"));
                                $("#animal").animalchooser("clear");
                                $("#person").personchooser("clear");
                                $("#movement").select("value", "0");
                                if (controller.animal) {
                                    $("#animal").animalchooser("loadbyid", controller.animal.ID);
                                }
                                if (controller.person) {
                                    $("#person").personchooser("loadbyid", controller.person.ID);
                                    donations.update_movements(controller.person.ID);
                                }
                                if (controller.name == "move_donations") {
                                    $("#animal").animalchooser("loadbyid", controller.animalid);
                                    $("#person").personchooser("loadbyid", controller.ownerid);
                                    donations.update_movements(controller.ownerid);
                                }
                                $("#quantity").val("1");
                                $("#type").select("value", config.str("AFDefaultDonationType"));
                                $("#payment").select("value", config.str("AFDefaultPaymentMethod"));
                                $("#giftaid").prop("checked", false);
                                $("#receiptnumber").val("");
                                $("#receiptnumberrow").hide();
                                $("#amount").currency("value", 0);
                                $("#vat").prop("checked", false); 
                                $("#vat").change();
                                donations.type_change(); // this will re-enable vat box if the type has it
                                $("#isfundingsource").change();
                            }
                        });
                    } 
                },
                { id: "delete", text: _("Delete"), icon: "delete", enabled: "multi", perm: "odod", 
                    click: async function() { 
                        await tableform.delete_dialog();
                        tableform.buttons_default_state(buttons);
                        let ids = tableform.table_ids(table);
                        await common.ajax_post("donation", "mode=delete&ids=" + ids);
                        tableform.table_remove_selected_from_json(table, controller.rows);
                        tableform.table_update(table);
                        donations.calculate_total();
                    } 
                },
                { id: "receive", text: _("Receive"), icon: "complete", enabled: "multi", tooltip: _("Mark selected payments received"), perm: "ocod",
                    click: async function() {
                        let ids = tableform.table_ids(table);
                        await common.ajax_post("donation", "mode=receive&ids=" + ids);
                        $.each(controller.rows, function(i, v) {
                        if (tableform.table_id_selected(v.ID)) {
                            v.DATE = format.date_iso(new Date());
                        }
                        });
                        tableform.table_update(table);
                        donations.calculate_total();
                    }
                },
                { id: "document", text: _("Receipt/Invoice"), icon: "document", enabled: "multi", perm: "gaf", 
                    tooltip: _("Generate document from this payment"), type: "buttonmenu" },
                { id: "processor", text: _("Request Payment"), icon: "web", enabled: "one", perm: "emo", 
                    tooltip: _("Send an email request for payment via a payment processor"), type: "buttonmenu" },
                { id: "offset", type: "dropdownfilter", 
                    options: [ 
                        "m0|" + _("Received today"),
                        "m1|" + _("Received in last day"),
                        "m7|" + _("Received in last week"), 
                        "m31|" + _("Received in last month"),
                        "m365|" + _("Received in last year"),
                        "d0|" + _("Overdue"),
                        "p7|" + _("Due in next week"), 
                        "p31|" + _("Due in next month"), 
                        "p365|" + _("Due in next year") ],
                    click: function(selval) {
                        common.route(controller.name + "?offset=" + selval);
                    },
                    hideif: function(row) {
                        // Don't show for animal or person records
                        if (controller.animal || controller.person || controller.name == 'move_donations') {
                            return true;
                        }
                    }
                }
            ];
            this.buttons = buttons;
            this.dialog = dialog;
            this.table = table;
        },

        validation: function() {
            if ($("#due").val() == "" && $("#received").val() == "") {
                validate.notblank(["received", "due"]);
                return false;
            }
            return true;
        },

        type_change: function() {
            let dc = common.get_field(controller.donationtypes, $("#type").select("value"), "DEFAULTCOST"),
                dv = common.get_field(controller.donationtypes, $("#type").select("value"), "ISVAT");
            $("#unitprice, #amount").currency("value", dc);
            $("#vat").prop("checked", dv == 1);
            $("#vat").change();
            if (config.bool("DonationQuantities")) {
                $("#amount").currency("value", format.to_int($("#quantity").val()) * $("#unitprice").currency("value"));
                donations.amount_change();
            }
        },

        update_movements: async function(personid) {
            let response = await common.ajax_post("donation", "mode=personmovements&personid=" + personid);
            let h = "<option value=\"0\"></option>";
            $.each(jQuery.parseJSON(response), function(i,v) {
                h += "<option value=\"" + v.ID + "\">";
                h += v.ADOPTIONNUMBER + " - " + v.MOVEMENTNAME + ": " + v.ANIMALNAME;
                h += "</option>";
            });
            $("#movement").html(h);
            if (donations.dialog_row && donations.dialog_row.MOVEMENTID) {
                $("#movement").select("value", donations.dialog_row.MOVEMENTID);
            }
            $("#movementrow").fadeIn();
        },

        set_extra_fields: function(row) {
            if (controller.animal) {
                row.ANIMALNAME = controller.animal.ANIMALNAME;
                row.SHELTERCODE = controller.animal.SHELTERCODE;
                row.SHORTCODE = controller.animal.SHORTCODE;
            }
            else if (donations.lastanimal) {
                row.ANIMALNAME = donations.lastanimal.ANIMALNAME;
                row.SHELTERCODE = donations.lastanimal.SHELTERCODE;
                row.SHORTCODE = donations.lastanimal.SHORTCODE;
            }
            else {
                row.ANIMALNAME = "";
                row.SHELTERCODE = "";
                row.SHORTCODE = "";
            }
            if (controller.person) {
                row.OWNERCODE = controller.person.OWNERCODE;
                row.OWNERNAME = controller.person.OWNERNAME;
                row.OWNERADDRESS = controller.person.OWNERADDRESS;
                row.EMAILADDRESS = controller.person.EMAILADDRESS;
                row.HOMETELEPHONE = controller.person.HOMETELEPHONE;
                row.WORKTELEPHONE = controller.person.WORKTELEPHONE;
                row.MOBILETELEPHONE = controller.person.MOBILETELEPHONE;
            }
            else if (donations.lastperson) {
                row.OWNERCODE = donations.lastperson.OWNERCODE;
                row.OWNERNAME = donations.lastperson.OWNERNAME;
                row.OWNERADDRESS = donations.lastperson.OWNERADDRESS;
                row.EMAILADDRESS = donations.lastperson.EMAILADDRESS;
                row.HOMETELEPHONE = donations.lastperson.HOMETELEPHONE;
                row.WORKTELEPHONE = donations.lastperson.WORKTELEPHONE;
                row.MOBILETELEPHONE = donations.lastperson.MOBILETELEPHONE;
            }
            row.DONATIONNAME = common.get_field(controller.donationtypes, row.DONATIONTYPEID, "DONATIONNAME");
            row.PAYMENTNAME = common.get_field(controller.paymentmethods, row.DONATIONPAYMENTID, "PAYMENTNAME");
            row.FREQUENCYNAME = common.get_field(controller.frequencies, row.FREQUENCY, "FREQUENCY");
        },

        /** Calculates the totals line at the bottom of the table */
        calculate_total: function() {
            let tot = 0, due = 0, vat = 0, net = 0, fee = 0;
            $.each(controller.rows, function(i, v) {
                if (v.DATE) { tot += v.DONATION; net += v.DONATION; }
                else { due += v.DONATION; }
                if (v.FEE) { fee += v.FEE; net -= v.FEE; }
                if (v.VATAMOUNT) { vat += v.VATAMOUNT; net -= v.VATAMOUNT; }
            });
            $("#tdue").toggle(due > 0);
            $("#tgross").toggle(tot > 0);
            $("#tnet").toggle(net > 0);
            $("#tfee").toggle(fee > 0);
            $("#tvat").toggle(vat > 0);
            $("#duetotal").html(format.currency(due));
            $("#grosstotal").html(format.currency(tot));
            $("#nettotal").html(format.currency(net));
            $("#feetotal").html(format.currency(fee));
            $("#vattotal").html(format.currency(vat));
            $("#totals").toggle(due > 0 || tot > 0 || net > 0 || fee > 0 || vat > 0);
        },

        /** Calculates the vat amount from the amount.
         *  Note that if VATExclusive is on and you call this function multiple times, it will keep increasing the amount. */
        calculate_vat: function() {
            if (config.bool("VATExclusive")) {
                $("#vatamount").currency("value", common.tax_from_exclusive($("#amount").currency("value"), $("#vatrate").val()));
                $("#amount").currency("value", $("#amount").currency("value") + $("#vatamount").currency("value"));
            }
            else {
                $("#vatamount").currency("value", common.tax_from_inclusive($("#amount").currency("value"), $("#vatrate").val()));
            }
        },

        /** What to do when the amount is changed. 
         * If we're adding a new payment, always recalculate the VAT 
         * If we're editing, and VAT inclusive mode is on, don't recalculate to avoid confusion 
         *     as amount_change can be triggered by other events */
        amount_change: function() {
            if (donations.create_semaphore) { donations.calculate_vat(); }
            else if (!donations.create_semaphore && !config.bool("VATExclusive")) { donations.calculate_vat(); }
        },

        /** Shows the vat fields based on whether the vat checkbox is set */
        vat_change: function() {
            if ($("#vat").prop("checked")) {
                if (donations.create_semaphore == true) {
                    $("#vatratechoice").change();
                    $("#vatratechoicerow").fadeIn();
                    $("#vatraterow").fadeOut();
                } else {
                    $("#vatraterow").fadeIn();
                }
                
                $("#vatamountrow").fadeIn();
            }
            else {
                $("#vatamount").currency("value", "0");
                $("#vatrate").val("0"); 
                $("#vatratechoicerow").fadeOut();
                $("#vatraterow").fadeOut();
                $("#vatamountrow").fadeOut();
            }
        },

        render: function() {
            let s = "";
            this.model();
            s += tableform.dialog_render(this.dialog);
            s += '<div id="button-document-body" class="asm-menu-body">' +
                '<ul class="asm-menu-list">' +
                edit_header.template_list(controller.templates, "DONATION", 0) +
                '</ul></div>';
            s += '<div id="button-processor-body" class="asm-menu-body">' + 
                '<ul class="asm-menu-list">';
            if (config.str("PayPalEmail")) {
                s += '<li id="button-paypal" class="processorbutton asm-menu-item"><a '
                        + ' target="_blank" href="#">' + html.icon("paypal") + ' ' + _("PayPal") + '</a></li>';
            }
            if (config.str("StripeKey")) {
                s += '<li id="button-stripe" class="processorbutton asm-menu-item"><a '
                        + ' target="_blank" href="#">' + html.icon("stripe") + ' ' + _("Stripe") + '</a></li>';
            }
            if (config.str("SquareAccessToken") && config.str("SquareLocationID")) {
                s += '<li id="button-square" class="processorbutton asm-menu-item"><a '
                        + ' target="_blank" href="#">' + html.icon("square") + ' ' + _("Square") + '</a></li>';
            }
            if (config.str("CardcomUserName")) {
                s += '<li id="button-cardcom" class="processorbutton asm-menu-item"><a '
                        + ' target="_blank" href="#">' + html.icon("cardcom") + ' ' + _("Cardcom") + '</a></li>';
                s += '<li id="button-cardcom-email" class="processorbutton asm-menu-item"><a '
                        + ' target="_blank" href="#">' + html.icon("cardcom") + ' ' + _("Cardcom by Email") + '</a></li>';

                if (controller.person && controller.person.EXTRAIDS) {
                    // Cardcom token payment provider only works in the context of a person who has stored tokens
                    let extra_ids = new URLSearchParams(controller.person.EXTRAIDS.replace(/\|/g, '&'));
                    if (config.str("CardcomUseToken") && extra_ids.get("Cardcom_Token")>"") {
                        s += '<li id="button-cardcom-token" class="processorbutton asm-menu-item"><a '
                            + ' target="_blank" href="#">' + html.icon("cardcom") + ' ' + _("Cardcom Token Charge") + '</a></li>';
                    }
                }
            }

            s += '</ul></div>';
            s += '<div id="emailform"></div>';
            s += '<div id="paymentconfirmation" style="display: none" title="' + html.title(_("Are you sure?")) + '"></div>';
            if (controller.name == "animal_donations") {
                s += edit_header.animal_edit_header(controller.animal, "donations", controller.tabcounts);
            }
            else if (controller.name == "person_donations") {
                s += edit_header.person_edit_header(controller.person, "donations", controller.tabcounts);
            }
            else if (controller.name == 'move_donations') {
                s +=  [html.content_header(_("Settle Payments")),
                '<div class="ui-state-highlight ui-corner-all" style="margin-top: 5px; padding: 0 .7em;">',
                '<p class="centered"><span class="ui-icon ui-icon-info"></span>',
                common.base64_decode(controller.message),
                '</p>',
                '</div>'].join("\n");              
            }
            else {
                s += html.content_header(this.title());
            }
            s += tableform.buttons_render(this.buttons);
            s += tableform.table_render(this.table);
            s += '<div id="totals" class="ui-state-highlight ui-corner-all" style="margin-top: 20px; padding: 0 .7em">';
            s += '<p><span class="ui-icon ui-icon-info"></span>';
            s += '<span id="tdue">' + _("Due") + ': <span class="strong" id="duetotal"></span></span> ';
            s += '<span id="tgross">' + _("Gross") + ': <span class="strong" id="grosstotal"></span></span> ';
            if (config.bool("VATEnabled")) {
                s += '<span id="tvat">' + _("Sales Tax") + ': <span class="strong" id="vattotal"></span></span> ';
            }
            s += '<span id="tfee">' + _("Fees") + ': <span class="strong" id="feetotal"></span></span> ';
            s += '<span id="tnet">' + _("Net") + ': <span class="strong" id="nettotal"></span></span> ';
            s += '</p></div>';
            if (controller.name == "move_donations") {
                s += '<div class="centered" style="padding: 5px"><button id="button-next">' + html.icon("movement") + ' ' + _("Next") + '</button></div>';
            }
            s += html.content_footer();
            return s;
        },

        bind: function() {

            tableform.dialog_bind(this.dialog);
            tableform.buttons_bind(this.buttons);
            tableform.table_bind(this.table, this.buttons);

            if (controller.name.indexOf("animal_") != -1) {
                $("#animalrow").hide();
            }
            if (controller.name.indexOf("person_") != -1) {
                $("#personrow").hide();
            }
            if (asm.locale != "en_GB") {
                $("#giftaidrow").hide();
            }

            if (controller.name == "move_donations") {
                $("#button-next").button().click(async function() {
                    $("#button-next").button("disable");
                    try {
                        let u = "move_gendoc?" +
                            "linktype=MOVEMENT&id=" + controller.id +
                            "&message=" + encodeURIComponent(controller.message);
                        common.route(u);
                    }
                    catch(err) {
                        log.error(err, err);
                        $("#button-next").button("enable");
                    }
                });                
            }

            $("#movementrow").hide();

            $("#animal").on("change loaded", function(event, rec) {
                donations.lastanimal = rec;
            });

            $("#funding").on("change", function() {
                if ($("#funding").val() == "0") {
                    $("#paymentrow").show();
                    $("#chequenumberrow").show();
                    $("#frequencyrow").show();
                    $("#duerow").show();
                } else {
                    $("#paymentrow").hide();
                    $("#chequenumberrow").hide();
                    $("#frequencyrow").hide();
                    $("#duerow").hide();
                }
            });

            $("#isfundingsource").on("change", function() {
                if ( $("#isfundingsource").prop("checked") ) {
                    $("#funding").val(0);
                    $("#fundingrow").hide();
                } else if (config.bool("FundedPaymentsEnabled")) {
                    $("#fundingrow").show();
                }
            });

            $("#person").on("change", function(event, rec) {
                donations.lastperson = rec;
                donations.update_movements(rec.ID);
                $("#giftaid").prop("checked", rec.ISGIFTAID == 1);
            });

            $("#person").on("loaded", function(event, rec) {
                donations.lastperson = rec;
                if (donations.create_semaphore) {
                    $("#giftaid").prop("checked", rec.ISGIFTAID == 1);
                }
            });

            $("#type").change(function() {
                donations.type_change();
            });

            $("#quantity, #unitprice").blur(function() {
                $("#amount").currency("value", format.to_int($("#quantity").val()) * $("#unitprice").currency("value"));
                donations.amount_change();
            });

            $("#amount").change(donations.amount_change);
            $("#vat").change(donations.vat_change);
            $("#vatratechoice").change(function() {
                let taxrate = common.get_field(controller.taxrates, $("#vatratechoice").val(), "TAXRATE") || 0.0;
                $("#vatrate").val(taxrate);
                $("#vatrate").change();
            });
            $("#vatrate").change(donations.calculate_vat);

            $("#emailform").emailform();

            // Payment processor handling
            const payment_processor_email_dialog = async function(processor_name) {
                let row = tableform.table_selected_row(donations.table);
                $("#button-processor").asmmenu("hide_all");
                header.hide_error();
                if (!row) { return; }
                if (row.DATE) { header.show_error(_("This payment has already been received")); return; }
                let paymentlink = await common.ajax_post("donation", "mode=paymenturl&processor=" + processor_name + "&person=" + row.OWNERID + "&payref=" + row.OWNERCODE + "-" + row.RECEIPTNUMBER + "&subject=" + row.DONATIONNAME);
                $("#emailform").emailform("show", {
                    title: _("Email request for payment"),
                    post: "donation",
                    formdata: "mode=emailrequest&processor=" + processor_name + "&person=" + 
                        row.OWNERID + "&payref=" + row.OWNERCODE + "-" + row.RECEIPTNUMBER,
                    name: row.OWNERNAME,
                    email: row.EMAILADDRESS,
                    donationids: tableform.table_ids(donations.table),
                    subject: row.COMMENTS || row.DONATIONNAME,
                    templates: controller.templates,
                    logtypes: controller.logtypes,
                    url: paymentlink,
                    urltext: _("Pay Here"),
                    message: _("Please use the link below to pay.")
                });
            };
            $("#button-paypal").click(function() {
                payment_processor_email_dialog("paypal");
                return false;
            });
            $("#button-stripe").click(function() {
                payment_processor_email_dialog("stripe");
                return false;
            });
            $("#button-square").click(function() {
                payment_processor_email_dialog("square");
                return false;
            });
            
            $("#button-cardcom").click(function() {
                payment_processor_popup("cardcom");
                return false;
            });

            $("#button-cardcom-email").click(function() {
                payment_processor_email_dialog("cardcom");
                return false;
            });

            $("#button-cardcom-token").click(function() {
                payment_processor_confirmation_dialog("cardcom");
                return false;
            });

            const payment_processor_confirmation_dialog = async function(processor_name) {
                let row = tableform.table_selected_row(donations.table);
                header.hide_error();
                if (!row) { return; }
                if (row.DATE) { header.show_error(_("This payment has already been received")); return; }
                // compute total sum
                let receiptnumber = row.RECEIPTNUMBER;
                let total = 0.0;
                $.each(controller.rows, function(i, v) {
                    if (v.RECEIPTNUMBER == receiptnumber) { 
                        total += v.DONATION;  
                        if (v.VATAMOUNT > 0) { total += v.VATAMOUNT;  }
                    }
                });
                //total = total / 100.0;
                // extract token details
                let extra_ids = new URLSearchParams(controller.person.EXTRAIDS.replace(/\|/g, '&'));
                let card_last_4 = extra_ids.get("Cardcom_Last4Digits");
                let card_validity = extra_ids.get("Cardcom_CardValidity");

                // Close menu
                $("#button-processor").asmmenu("hide_all");

                //TODO: generate cardcom payments dropdown
                let cardcom_payments = "";
                for(let i = 1; i <= config.integer("CardcomMaxInstallments"); i++) {
                    cardcom_payments += '<option value="' + i.toString() + '">' + i.toString() + '</option>';
                }
                // show confirmation dialog
                $("#paymentconfirmation").html("<br/>" + _("Credit card") + ": " + "****-****-****-" + card_last_4 
                    + "<br/>" + _("Expiration") +": " + card_validity 
                    + "<br/>" + _("Total") + ": " + format.currency(total.toString()) 
                    + '<br/><label for="cardcom-installments">' + _("Payments") + "</label>: " + '<select name="cardcom-installments" id="cardcom-installments">'
                    + cardcom_payments
                    + '</select>'
                    );

                await tableform.show_okcancel_dialog("#paymentconfirmation", _("Yes"));
                let formdata = "mode=tokencharge&processor=" + processor_name + "&person=" +
                        row.OWNERID + "&payref=" + row.OWNERCODE + "-" + row.RECEIPTNUMBER +
                        "&installments=" + $('#cardcom-installments option:selected').val();
                const response = await common.ajax_post("donation", formdata);
                // Attempt to save any changes before viewing the diary tab
                let json = jQuery.parseJSON(response);
                if (json.hasOwnProperty("message")) {
                    var timer = setInterval(function() { 
                            clearInterval(timer); 
                            setTimeout(() => { common.route_reload(); }, 800);
                            setTimeout(() => { header.show_info(_(json.message)); }, 850);
                    }, 1000);
                    return;
                }
                else {
                    header.show_error(_(json.error)); return;
                }
            };

            // Returns the USB serial number of a connected payment terminal listed in
            // the CardcomUSBDevices option, or "" if there is none (or the browser doesn't
            // support WebUSB, eg: Safari/Firefox). The serial is then mapped to a Cardcom
            // terminal number on the server, using the CardcomDeviceTerminals option.
            //
            // REQUIRES: Chrome must allow this site to access the device, otherwise
            // navigator.usb.getDevices() returns nothing and the default (virtual)
            // terminal is used. To allow it without any user prompt, set the Chrome
            // policy WebUsbAllowDevicesForUrls (via Chrome Enterprise Core, Group Policy
            // or Intune) to, eg for the PAX A35 (vendor 0x2fb8 = 12216, product 0x236e = 9070):
            //   [{"devices": [{"vendor_id": 12216, "product_id": 9070}],
            //     "urls": ["https://service.sheltermanager.com"]}]
            // using decimal IDs and the origin ASM is served from. Check that it
            // applied at chrome://policy
            const cardcom_device_serial = async function() {
                if (!config.str("CardcomUserName") || !navigator.usb) { return ""; }
                try {
                    const hex = function(n) { return n.toString(16).padStart(4, "0"); };
                    const wanted = config.str("CardcomUSBDevices").toLowerCase().split(",")
                        .map(function(s) { return s.trim(); }).filter(function(s) { return s; });
                    const devices = await navigator.usb.getDevices();
                    for (const d of devices) {
                        if (d.serialNumber && wanted.includes(hex(d.vendorId) + ":" + hex(d.productId))) {
                            return d.serialNumber;
                        }
                    }
                }
                catch (e) {
                    log.error("cardcom_device_serial: " + e);
                }
                return "";
            };

            // Payment processor handling
            const payment_processor_popup = async function(processor_name) {
                let row = tableform.table_selected_row(donations.table);
                header.hide_error();
                if (!row) { return; }
                if (row.DATE) { header.show_error(_("This payment has already been received")); return; }

                let formdata = "mode=popuprequest&processor=" + processor_name + "&person=" +
                    row.OWNERID + "&payref=" + row.OWNERCODE + "-" + row.RECEIPTNUMBER;
                if (processor_name == "cardcom") {
                    formdata += "&deviceserial=" + encodeURIComponent(await cardcom_device_serial());
                }
                const response = await common.ajax_post("donation", formdata);
                // Close menu
                $("#button-processor").asmmenu("hide_all");
                // Attempt to save any changes before viewing the diary tab
                let json = jQuery.parseJSON(response);
                if (json.url) {
                    let winparams = "height=600,width=600";
                    let win = window.open(json.url, "cardcom-dialog",winparams);
                    let timer = setInterval(function() { 
                        if (win.closed) {
                            clearInterval(timer); 
                            setTimeout(common.route_reload(), 800);
                        }
                    }, 1000);
                }
                else {
                    header.show_error(_(json.error)); return;
                }
            };
            
            // if there are no available payment processors, hide the button
            if ($("#button-processor-body li").length == 0) {
                $("#button-processor").hide();
            }

            // Add click handlers to templates
            $(".templatelink").click(function() {
                // Update the href as it is clicked so default browser behaviour
                // continues on to open the link in a new window
                let template_name = $(this).attr("data");
                let ids = tableform.table_ids(donations.table);
                $(this).prop("href", "document_gen?linktype=DONATION&id=" + ids + "&dtid=" + template_name);
            });
        },

        sync: function() {

            this.calculate_total();

            // If an offset is given in the querystring, update the select
            if (common.querystring_param("offset")) {
                $("#offset").select("value", common.querystring_param("offset"));
            }

        },

        destroy: function() {
            common.widget_destroy("#animal");
            common.widget_destroy("#person");
            common.widget_destroy("#emailform");
            common.widget_destroy("#paymentconfirmation", "dialog");
            tableform.dialog_destroy();
            this.create_semaphore = false;
            this.lastanimal = null;
            this.lastperson = null;
            this.dialog_row = null;
        },

        name: "donations",
        animation: function() { return controller.name == "donation" ? "book" : "formtab"; },

        title:  function() { 
            let t = "";
            if (controller.name == "animal_donations") {
                t = common.substitute(_("{0} - {1} ({2} {3} aged {4})"), { 
                    0: controller.animal.ANIMALNAME, 1: controller.animal.CODE, 2: controller.animal.SEXNAME,
                    3: controller.animal.SPECIESNAME, 4: controller.animal.ANIMALAGE }); 
            }
            else if (controller.name == "person_donations") { t = controller.person.OWNERNAME; }
            else if (controller.name == "donation") { t = _("Payment Book"); }
            return t;
        },

        routes: {
            "animal_donations": function() { common.module_loadandstart("donations", "animal_donations?id=" + this.qs.id); },
            "person_donations": function() { common.module_loadandstart("donations", "person_donations?id=" + this.qs.id); },
            "move_donations": function() { common.module_loadandstart("donations", "move_donations?" + this.rawqs); },
            "donation": function() { common.module_loadandstart("donations", "donation?" + this.rawqs); }
        }


    };

    common.module_register(donations);

});
