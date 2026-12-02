import asyncio
import json

from google import genai
from google.genai import types
from websockets.exceptions import ConnectionClosed

from . import config, tools as tool_impl
from .gemini_tools_schema import TOOLS, build_system_instruction
from .hub import hub

_client = genai.Client(api_key=config.GOOGLE_API_KEY)


class CallSession:
    """Bridges one borrower WebSocket connection to one Gemini Live session.

    Field/method names verified against google-genai==1.40.0 (LiveConnectConfig,
    LiveServerMessage.server_content/tool_call, AsyncSession.send_realtime_input/
    send_tool_response/receive). If you upgrade the SDK and something breaks,
    diff `google.genai.types` for the installed version against this module.
    """

    def __init__(self, loan_id: str, borrower_ws):
        self.loan_id = loan_id
        self.borrower_ws = borrower_ws
        self.live_session = None
        self._agent_ending = False
        self._end_reason = ""

    async def run(self):
        loan = await tool_impl.get_loan_status(self.loan_id)
        live_config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=build_system_instruction(
                self.loan_id,
                config.MAX_EXTENSION_DAYS,
                borrower_name=loan.get("borrower_name", "the borrower"),
                borrower_dob=loan.get("dob", "unknown"),
            ),
            tools=TOOLS,
            output_audio_transcription={},
            input_audio_transcription={},
        )
        try:
            async with _client.aio.live.connect(model=config.GEMINI_LIVE_MODEL, config=live_config) as session:
                self.live_session = session
                await hub.broadcast(self.loan_id, {"type": "call_started", "loan_id": self.loan_id})
                audio_in_task = asyncio.create_task(self._pump_browser_audio_in())
                events_out_task = asyncio.create_task(self._pump_gemini_events_out())
                done, pending = await asyncio.wait(
                    {audio_in_task, events_out_task}, return_when=asyncio.FIRST_COMPLETED
                )
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
                for task in done:
                    task.result()
                if self._agent_ending:
                    await self._notify_borrower_call_completed(self._end_reason)
        except ConnectionClosed as exc:
            print(f"[CallSession] loan={self.loan_id} Gemini Live session closed: {exc}")
            await self._notify_borrower_error("Connection to Kiran was lost. Please hang up and call again.")
        except Exception as exc:
            print(f"[CallSession] loan={self.loan_id} ended with error: {exc!r}")
            await self._notify_borrower_error("Something went wrong. Please hang up and call again.")
        finally:
            await hub.broadcast(self.loan_id, {"type": "call_ended", "loan_id": self.loan_id})
            try:
                await self.borrower_ws.close()
            except Exception:
                pass

    async def _notify_borrower_error(self, message: str):
        try:
            await self.borrower_ws.send_text(json.dumps({"type": "session_error", "message": message}))
        except Exception:
            pass

    async def _notify_borrower_call_completed(self, reason: str):
        try:
            await self.borrower_ws.send_text(json.dumps({"type": "call_completed", "reason": reason}))
        except Exception:
            pass

    async def _pump_browser_audio_in(self):
        try:
            while True:
                message = await self.borrower_ws.receive()
                if message.get("type") == "websocket.disconnect":
                    break
                data = message.get("bytes")
                if data:
                    await self.live_session.send_realtime_input(
                        audio=types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                    )
                    continue
                text = message.get("text")
                if text:
                    payload = json.loads(text)
                    if payload.get("type") == "end_call":
                        break
        except Exception:
            pass

    async def _pump_gemini_events_out(self):
        # session.receive() yields exactly one model turn then stops (see
        # google/genai/live.py: it breaks its internal loop right after
        # turn_complete). A live call has many turns, so we must re-enter
        # receive() for every turn, not just the first one.
        while True:
            async for message in self.live_session.receive():
                server_content = getattr(message, "server_content", None)
                if server_content:
                    input_transcription = getattr(server_content, "input_transcription", None)
                    if input_transcription and input_transcription.text:
                        await tool_impl.log_transcript(self.loan_id, "borrower", input_transcription.text)
                        await self.borrower_ws.send_text(
                            json.dumps({"type": "transcript", "speaker": "borrower", "text": input_transcription.text})
                        )

                    output_transcription = getattr(server_content, "output_transcription", None)
                    if output_transcription and output_transcription.text:
                        await tool_impl.log_transcript(self.loan_id, "kiran", output_transcription.text)
                        # hub.broadcast (inside log_transcript) only reaches the officer
                        # console; the borrower screen needs this directly too, both for
                        # its own caption and to pair words with audio chunks for lip-sync.
                        await self.borrower_ws.send_text(
                            json.dumps({"type": "transcript", "speaker": "kiran", "text": output_transcription.text})
                        )

                    model_turn = getattr(server_content, "model_turn", None)
                    if model_turn:
                        for part in model_turn.parts:
                            inline_data = getattr(part, "inline_data", None)
                            if inline_data and inline_data.data:
                                await self.borrower_ws.send_bytes(inline_data.data)

                    if getattr(server_content, "interrupted", False):
                        await self.borrower_ws.send_text(json.dumps({"type": "interrupted"}))

                tool_call = getattr(message, "tool_call", None)
                if tool_call:
                    await self._handle_tool_call(tool_call)
                    # Don't return immediately: end_call can arrive mid-turn,
                    # before the rest of Kiran's spoken goodbye has streamed.
                    # Keep forwarding this turn's remaining messages and only
                    # stop once the turn actually finishes (loop below).

            if self._agent_ending:
                return

    async def _handle_tool_call(self, tool_call):
        responses = []
        for fc in tool_call.function_calls:
            impl = tool_impl.FUNCTION_IMPL.get(fc.name)
            args = dict(fc.args or {})
            if impl is None:
                result = {"error": "unknown_function"}
            else:
                result = await impl(self.loan_id, **args)
            if fc.name == "end_call":
                self._agent_ending = True
                self._end_reason = result.get("reason", "")
            responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
            await hub.broadcast(
                self.loan_id,
                {"type": "tool_call", "name": fc.name, "args": args, "result": result},
            )
        await self.live_session.send_tool_response(function_responses=responses)
