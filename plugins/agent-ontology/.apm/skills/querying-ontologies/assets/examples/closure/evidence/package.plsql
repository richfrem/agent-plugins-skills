PROCEDURE close_case IS BEGIN IF active_hold THEN reject_request; ELSE set_state('CLOSED'); END IF; END;
