local mp = require 'mp'
local last = 0
mp.observe_property('time-pos', 'number', function(_, t)
    if t then last = math.max(0, math.floor(t)) end
end)
mp.register_event('end-file', function(event)
    local f = assert(io.open(os.getenv('SER_RESULT'), 'w'))
    f:write(last, ' ', event.reason or 'error')
    f:close()
end)
