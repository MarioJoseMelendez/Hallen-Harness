from pydantic_ai import Agent

root_agent = Agent(
    'google:gemini-3.5-flash',
    name='root_agent',
    description='A helpful assistant for user questions.',
    instructions='Answer user questions to the best of your knowledge',
)
