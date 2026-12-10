// Requests to the simulator backend (ressources/simulator_ressource.py). Almost every command changes the state of the
// simulator, and a command that overlaps another one would work on half of its result (e.g. "Next" while "Check" is
// still searching for transitions). So the requests run one after another: while one runs, the simulator buttons are
// disabled and further requests are dropped. The backend also locks each simulator, for several browser tabs or users.

// the buttons of the simulator tab (requirements page) and of the simulator modal
const SIMULATOR_CONTROLS = '#simulator-pane button, #simulator_modal .modal-body button'

let request_running = false

/**
 * Send a command to the simulator backend.
 * @param type HTTP method ('GET', 'POST' or 'DELETE')
 * @param data request data, including the command
 * @param on_success optional, called with response.data if the command succeeded
 */
function simulator_request(type, data, on_success) {
    if (request_running) {
        return
    }
    request_running = true

    // only enable again what was enabled before (some buttons are disabled depending on the simulator state)
    const disabled_controls = $(SIMULATOR_CONTROLS).not(':disabled').prop('disabled', true)
    $('body').addClass('simulator-request-running')

    function finish() {
        request_running = false
        disabled_controls.prop('disabled', false)
        $('body').removeClass('simulator-request-running')
    }

    $.ajax({
        type: type, url: 'simulator', data: data,
        success: function (response) {
            // before on_success, which may disable buttons depending on the new simulator state
            finish()

            if (response.success === false) {
                alert(response.errormsg)
                return
            }

            if (on_success) {
                on_success(response.data)
            }
        },
        error: function (jqXHR, textStatus, errorThrown) {
            finish()
            alert('Simulator request failed: ' + (errorThrown || textStatus))
        }
    })
}

exports.simulator_request = simulator_request
