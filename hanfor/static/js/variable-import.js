require('gasparesganga-jquery-loading-overlay');
require('bootstrap');
require('datatables.net-bs5');
require('datatables.net-select-bs5');
require('jquery-ui/ui/widgets/autocomplete');
require('jquery-ui/ui/effects/effect-highlight');
require('./bootstrap-tokenfield.js');
//require('datatables.net-colreorderwithresize-npm');
require('datatables.net-colreorder-bs5');
require('./bootstrap-confirm-button');


// Globals
let available_types = ['bool', 'int', 'real', 'unknown', 'CONST', 'ENUM', 'ENUMERATOR'];
let global_changes = false;
const { SearchNode } = require('./datatables-advanced-search.js');
let var_import_search_string = sessionStorage.getItem('var_import_search_string');
let search_tree = undefined;
let visible_columns = [true, true, true, true, true, true];


/**
 * Apply search tree on datatables data.
 * @param data
 * @returns {bool|XPathResult}
 */
function evaluate_search(data){
    return search_tree.evaluate(data, visible_columns);
}

/**
 * Update the search expression tree.
 */
function update_search() {
    var_import_search_string = $('#search_bar').val().trim();
    sessionStorage.setItem('var_import_search_string', var_import_search_string);
    search_tree = SearchNode.fromQuery(var_import_search_string);
}

function load_enumerators_to_modal(var_name, var_import_table) {
    let enum_div = $('#enumerators');
    enum_div.html('');
    let enum_html = '';
    var_import_table.rows( ).every( function () {
        let data = this.data();
        if ((var_name.length < data.name.length) && data.name.startsWith(var_name)) {
            if (typeof(data.result.name) !== 'undefined') {
                enum_html += '<p><code>' + data.name + '</code> : <code>' + data.result.const_val + '</code></p>';
            }
        }
    });

    enum_div.html(enum_html);
}


function load_constraints_to_container(data, var_object, constraints_container, type) {
    function add_constraints(constraints, handles = false, type = 'none') {
        let constraints_html = '';

        for (var key in constraints) {
            let constraint = constraints[key];
            if (constraint.origin !== type) {
                continue;
            }
            if (handles) {
                let text = '';
                let css_class = '';
                if (constraint.to_result) {
                    text = 'Included in result (click to toggle).';
                    css_class = 'btn-success';
                } else {
                    text = 'Not Included in result (click to toggle).';
                    css_class = 'btn-secondary'
                }
                constraints_html += '<div class="constraint-element">'
                constraints_html += '<button type="button" ' +
                    'data-type="' + type + '" ' +
                    'data-constrid="' + constraint.id + '" ' +
                    'class="btn ' + css_class + ' btn-sm constraint-handle">' +
                    text +
                    '</button>';
                constraints_html += '<pre>' + constraint.constraint + '</pre>';
                constraints_html += '</div>';
            } else {
                constraints_html += '<pre>' + constraint.constraint + '</pre>';
            }
        }
        return constraints_html;
    }

    let constraints_list_dom = $('#constraints_list');
    let constraints_html = '';
    if (type === 'result') {
        if ((typeof(data.target.constraints) !== 'undefined') && (data.target.constraints.length > 0)) {
            constraints_html += '<h6>From Target</h6>';
            constraints_html += add_constraints(data.available_constraints, true, 'target');
        }
        if ((typeof(data.source.constraints) !== 'undefined') && (data.source.constraints.length > 0)) {
            constraints_html += '<h6>From Source</h6>';
            constraints_html += add_constraints(data.available_constraints, true, 'source');
        }
    } else {
        constraints_html += add_constraints(data.available_constraints, false, type);
    }
    constraints_list_dom.html(constraints_html);
    constraints_container.show();
}


function load_modal(data, var_import_table, type) {
    let var_view_modal = $('#variable_modal');
    let var_value_form = $('#variable_value_form_group');
    let enum_controls = $('.enum-controls');
    let constraints_container = $('#constraints_container');
    let var_object = Object();
    let type_input = $('#variable_type');
    let variable_value = $('#variable_value');
    let save_variable_modal = $('#save_variable_modal');
    let title = '';

    type_input.prop('disabled', true);
    variable_value.prop('disabled', true);
    save_variable_modal.hide();
    global_changes = false;

    if (type === 'source') {
        var_object = data.source;
        title = 'Source Variable:';
    } else if (type === 'target') {
        var_object = data.target;
        title = 'Target Variable:';
    } else if (type === 'result') {
        title = 'Resulting Variable:';
        var_object = data.result;
        type_input.prop('disabled', false);
        variable_value.prop('disabled', false);
        save_variable_modal.show();
    }

    type_input.autocomplete({
        minLength: 0,
        source: available_types
    }).on('focus', function() { $(this).keydown(); });

    // Prepare modal
    $('#variable_modal_title').html(title + ' <code>' + data.name + '</code>');
    save_variable_modal.attr('data-name', data.name);
    type_input.val(var_object.type);
    var_value_form.hide();
    enum_controls.hide();
    constraints_container.hide();


    if (var_object.type === 'CONST' || var_object.type === 'ENUMERATOR') {
        var_value_form.show();
        variable_value.val(var_object.const_val);
        //variable_value_old.val(var_object.const_val);
    } else if (var_object.type === 'ENUM') {
        enum_controls.show();
        $('#enumerators').html('');
        load_enumerators_to_modal(var_object.name, var_import_table);
    }

    load_constraints_to_container(data, var_object, constraints_container, type);

    // Bind constraint handles
    $('.constraint-handle').click(function () {
        global_changes = true;
        let constraint_id = $(this).attr('data-constrid');
        let constraint = $(this).closest('div').find( "pre" );
        let row = var_import_table.row('#' + data.name);
        let row_data = row.data();

        constraint.effect("highlight", {color: 'green'}, 800);
        $(this).toggleClass("btn-success");
        $(this).toggleClass("btn-secondary");

        if ($(this).hasClass("btn-success")) {
            $(this).html('Included in result (click to toggle).');
            row_data.available_constraints[constraint_id].to_result = true;
        } else {
            $(this).html('Not Included in result (click to toggle).');
            row_data.available_constraints[constraint_id].to_result = false;
        }
        row.data(row_data);
    });

    // $('#var_view_modal_body').html(body_html);
    var_view_modal.modal('show');
}


function redraw_table(var_import_table) {
    var_import_table.draw('full-hold');
}


function modify_row_by_action(row, action, redraw = true, store = true) {
    let data = row.data();
    if ((action === 'source') && (data.action !== 'source')) {
        if (typeof(data.source.name) !== 'undefined') {
            data.result = data.source;
            data.action = 'source';
        }
    } else if ((action === 'target') && (data.action !== 'target')) {
        if (typeof(data.target.name) !== 'undefined') {
            data.result = data.target;
            data.action = 'target';
        }
    } else if (action === 'skip') {
        data.result = data.target;
        data.action =  (typeof(data.target.name) !== 'undefined' ? 'target' : 'skipped');
    }

    for (var key in data.available_constraints) {
        let constraint = data.available_constraints[key];
        data.available_constraints[key].to_result = constraint.origin === action;
    }

    if (redraw) {
        row.data(data).draw('full-hold');
    } else {
        row.data(data);
    }
    if (store) {
        store_changes(data);
    }
}


function get_selected_vars(variables_table) {
    let selected_vars = [];
    variables_table.rows( {selected:true} ).every( function () {
        let d = this.data();
        selected_vars.push(d['name']);
    });
    return selected_vars;
}


function apply_multiselect_action(var_import_table, action) {
    var_import_table.rows( {selected:true} ).every( function () {
        modify_row_by_action(this, action, false, false);
    });
    // redraw_table(var_import_table);
    store_changes();
}


function store_modal(var_table, target_row) {
    let var_view_modal = $('#variable_modal');
    let type_by_modal = $('#variable_type').val();
    let value_by_modal = $('#variable_value').val();
    let table_data = target_row.data();
    // First check if we have changes.
    let changes = false;
    if (table_data.result.type !== type_by_modal) {
        changes = true;
        table_data.result.type = type_by_modal;
    }
    if ((table_data.result.type === 'CONST' || table_data.result.type === 'ENUMERATOR') &&
        (table_data.result.const_val !== value_by_modal)) {
        changes = true;
        table_data.result.const_val = value_by_modal;
    }
    if (changes || global_changes) {
        table_data.action = 'custom';
        // Sync with backend.
        var_view_modal.LoadingOverlay('show');
        $.post( "api/" + session_id + "/store_variable",
            {
                row: JSON.stringify(table_data)
            },
            // Update var table on success or show an error message.
            function( data ) {
                var_view_modal.LoadingOverlay('hide', true);
                if (data['success'] === false) {
                    alert(data['errormsg']);
                } else {
                    target_row.data(table_data).draw('full-hold');
                    var_view_modal.modal('hide');
                    $(target_row.node()).effect("highlight", {color: 'green'}, 800);
                }
        });
    } else {
        var_view_modal.modal('hide');
    }
}


function store_changes(data = false) {
    let body = $('body');
    body.LoadingOverlay('show');

    // Fetch relevant changes
    let rows = Object();
    if (!data) {
        $( '#var_import_table' ).DataTable().rows( {selected:true} ).every( function () {
            let row = this.data();
            rows[row.name] = {
                action: row.action
            };
        });
    } else {
        rows[data.name] = {
            action: data.action
        }
    }

    rows = JSON.stringify(rows);

    // Send changes to backend.
    $.post( "api/" + session_id + "/store_table",
        {
            rows: rows
        },
        // Update requirements table on success or show an error message.
        function( data ) {
            body.LoadingOverlay('hide', true);
            if (data['success'] === false) {
                alert(data['errormsg']);
            }
    });
}


function apply_import(var_import_table) {
    let body = $('body');
    body.LoadingOverlay('show');

    // Send changes to backend.
    $.post( "api/" + session_id + "/apply_import",
        {},
        // Update requirements table on success or show an error message.
        function( data ) {
            body.LoadingOverlay('hide', true);
            if (data['success'] === false) {
                alert(data['errormsg']);
            } else {
                alert('Imported result variables.');
            }
    });
}


function delete_this_session() {
    let body = $('body');
    body.LoadingOverlay('show');

    $.post( "api/" + session_id + "/delete_me",
        {
            id: session_id
        },
        // Hop to Hanfor root after successful deletion.
        function( data ) {
            body.LoadingOverlay('hide', true);
            if (data['success'] === false) {
                alert(data['errormsg']);
            } else {
                window.location.href = base_url + "variables";
            }
    });
}


function apply_tools_action(var_import_table, action) {
    if (action === 'apply-import') {
        apply_import(var_import_table);
    }
    if (action === 'delete-session') {
        delete_this_session();
    }
}


$(document).ready(function() {
    // Prepare and load the variables table.
    let var_import_table = $('#var_import_table').DataTable({
        "paging": true,
        "stateSave": true,
        "select": {
            style:    'os',
            selector: 'td:first-child',
            headerCheckbox: false
        },
        "pageLength": 200,
        "responsive": true,
        "lengthMenu": [[10, 50, 100, 500, -1], [10, 50, 100, 500, "All"]],
        "dom": 'r<"dt-table-frame"t><"container"<"row"<"col-md-6"li><"col-md-6"p>>>',
        "ajax": "api/" + session_id + "/get_table_data",
        "deferRender": true,
        "rowId": 'name',
        "columns": [
            {
                // The mass selection column.
                "orderable": false,
                "targets": [0],
                "data": null,
                "render": $.fn.dataTable.render.select(),
                "className": "dt-select-cell"
            },
            {
                // The actions column.
                "data": function ( row, type, val, meta ) {
                    return row;
                },
                "targets": [1],
                "orderable": false,
                "render": function ( data, type, row, meta ) {
                    let result = '<div class="btn-group" role="group" aria-label="Basic example">'
                        + '<button type="button" data-action="skip" class="skip-btn btn btn-secondary'
                        + (data.action === 'skipped' ? ' active' : '') + '">Skip</button>'
                        + '<button type="button" data-action="source" class="source-btn btn btn-secondary'
                        + (data.action === 'source' ? ' active' : '') + '">Source</button>'
                        + '<button type="button" data-action="target" class="target-btn btn btn-secondary'
                        + (data.action === 'target' ? ' active' : '') + '">Target</button>'
                        + '<button type="button" data-action="custom" class="custom-btn btn btn-secondary'
                        + (data.action === 'custom' ? ' active' : '') + '">Custom</button>'
                        + '</div>';
                    return result;
                }
            },
            {
                // The attributes column.
                "data": function ( row, type, val, meta ) {
                    return row;
                },
                "targets": [1],
                "render": function ( data, type, row, meta ) {
                    let result = ``;
                    const has_source = typeof(data.source.name) !== 'undefined';
                    const has_target = typeof(data.target.name) !== 'undefined';

                    if (has_source && has_target) {
                        result += '<span class="badge bg-info">match_in_source_and_target</span>'
                        if (data.source.type !== data.target.type) {
                            result += '<span class="badge bg-info">unmatched_types</span>'
                        } else {
                            result += '<span class="badge bg-info">same_types</span>'
                        }
                    } else {
                        if (!has_source) {
                            result += '<span class="badge bg-info">no_match_in_source</span>'
                        }
                        if (!has_target) {
                            result += '<span class="badge bg-info">no_match_in_target</span>'
                        }
                    }
                    if (has_source && data.source.constraints.length > 0) {
                        result += '<span class="badge bg-info">source_has_constraints</span>'
                    }
                    if (has_target && data.target.constraints.length > 0) {
                        result += '<span class="badge bg-info">target_has_constraints</span>'
                    }
                    return result;
                }
            },
            {
                // The source column.
                "data": function ( row, type, val, meta ) {
                    return row.source;
                },
                "targets": [3],
                "render": function ( data, type, row, meta ) {
                    let result = '';
                    if (typeof(data.name) !== 'undefined') {
                        result = '<p class="var_link" data-type="source" style="cursor: pointer"><code>' +
                            data.name + '</code> <span class="badge bg-info">' + data.type + '</span></p>';
                    } else {
                        result = 'No match.'
                    }
                    return result;
                }
            },
            {
                // The target column.
                "data": function ( row, type, val, meta ) {
                    return row.target;
                },
                "targets": [4],
                "order": 'asc',
                "render": function ( data, type, row, meta ) {
                    let result = '';
                    if (typeof(data.name) !== 'undefined') {
                        result = '<p class="var_link" data-type="target" style="cursor: pointer"><code>' +
                            data.name + '</code><span class="badge bg-info">' + data.type + '</span>';
                    } else {
                        result = 'No match.'
                    }
                    return result;
                }

            },
            {
                // The result column.
                "data": function ( row, type, val, meta ) {
                    return row.result;
                },
                "targets": [5],
                "render": function ( data, type, row, meta ) {
                    let result = '';
                    if (typeof(data.name) !== 'undefined') {
                        result = '<p class="var_link" data-type="result" style="cursor: pointer"><code>' +
                            data.name + '</code><span class="badge bg-info">' + data.type + '</span>';
                    } else {
                        result = 'Skipped.'
                    }
                    return result;
                }
            }
        ],
        infoCallback: function( settings, start, end, max, total, pre ) {
            var api = this.api();
            var pageInfo = api.page.info();

            $('#clear-all-filters-text').html("Showing " + total +"/"+ pageInfo.recordsTotal + ". Clear all.");

            let result = "Showing " + start + " to " + end + " of " + total + " entries";
            result += " (filtered from " + pageInfo.recordsTotal + " total entries).";

            return result;
        },
        initComplete : function() {
            $('#search_bar').val(var_import_search_string);

            update_search();

            // Enable Hanfor specific table filtering.
            $.fn.dataTable.ext.search.push(
                function( settings, data, dataIndex ) {
                    // data contains the row. data[0] is the content of the first column in the actual row.
                    // Return true to include the row into the data. false to exclude.
                    return evaluate_search(data);
                }
            );

            this.api().draw();

        }
    });
    new $.fn.dataTable.ColReorder(var_import_table, {});

    // Bind big custom searchbar to search the table.
    $('#search_bar').keypress(function(e) {
        if(e.which === 13) { // Search on enter.
            update_search();
            var_import_table.draw();
        }
    });

    let var_import_table_body = $('#var_import_table tbody');

    // Add listener for variable link to modal.
    var_import_table_body.on('click', '.var_link', function (event) {
        // prevent body to be scrolled to the top.
        event.preventDefault();
        let data = var_import_table.row( $(this).parents('tr') ).data();
        let type = $(this).attr('data-type');
        load_modal(data, var_import_table, type);
    });
    
    $('#save_variable_modal').click(function () {
        let name = $(this).attr('data-name');
        let row = var_import_table.row('#' + name);
        store_modal(var_import_table, row);
    });

    $('#variable_type').on('change, focusout, keyup', function () {
        let var_value_form = $('#variable_value_form_group');
        if (['CONST', 'ENUMERATOR'].includes($( this ).val())) {
            var_value_form.show();
        } else {
            var_value_form.hide();
        }
    });

    // Add listener for table row action buttons.
    var_import_table_body.on('click', '.target-btn, .source-btn, .skip-btn', function (event) {
        // prevent body to be scrolled to the top.
        event.preventDefault();
        let row = var_import_table.row( $(this).parents('tr') );
        let action = $(this).attr('data-action');
        modify_row_by_action(row, action);
    });

    // Multiselect. Select single rows.
    $('.select-all-button').on('click', function (e) {
        // Toggle selection on
        if ($( this ).hasClass('btn-secondary')) {
            var_import_table.rows( {page:'current'} ).select();
        }
        else { // Toggle selection off
            var_import_table.rows( {page:'current'} ).deselect();
        }
        // Toggle button state.
        $('.select-all-button').toggleClass('btn-secondary btn-primary');
    });

    // Multiselect action buttons
    $('.action-btn').click(function (e) {
        apply_multiselect_action(var_import_table, $(this).attr('data-action'));
    });

    // Buttons that must be confirmed
    // $('#delete_session_button').confirmation({
    //   rootSelector: '#delete_session_button'
    // });

    // Tools Buttons
    $('#delete_session_button').bootstrapConfirmButton({
        onConfirm: function () {
            apply_tools_action(var_import_table, $(this).attr('data-action'))
        }
    })

    $('#apply_import_btn').click(function () {
        apply_tools_action(var_import_table, $(this).attr('data-action'));
    });

    // Toggle "Select all rows to `off` on user specific selection."
    var_import_table.on( 'user-select', function ( ) {
        let select_buttons = $('.select-all-button');
        select_buttons.removeClass('btn-primary');
        select_buttons.addClass('btn-secondary ');
    });

    // Clear all applied searches.
    $('.clear-all-filters').click(function () {
        $('#search_bar').val('').effect("highlight", {color: 'green'}, 500);
        update_search();
        var_import_table.draw();
    });
} );